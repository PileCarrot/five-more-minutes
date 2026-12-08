"""Continuous desk data collection on the Mac (runs alongside `python -m fmm`).

    python -m fmm.collect                 Mac activity + camera presence
    python -m fmm.collect --no-camera     Mac activity only

Sources (one CSV row per sample, appended, flushed every row):

  data/real/collect/mac_activity_<date>.csv   every 10 s
      idle_s        seconds since last keyboard/mouse input (IOHIDSystem)
      front_app     frontmost application name (lsappinfo)
      power         "AC" or "battery"; battery_pct

  data/real/collect/camera_<date>.csv          every 5 s
      faces         number of faces detected (frontal + profile Haar cascades)
      face_w_px     width of the largest face (proxy for distance to screen)
      brightness    mean grey level 0-255 (proxy for ambient light)

Privacy: frames are analysed in memory and discarded. No image is ever saved.
Needs `pip install "opencv-python<5"` for the camera (5.x dropped Haar cascades); macOS asks once for camera
permission for Terminal.
"""
from __future__ import annotations

import argparse
import csv
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "real" / "collect"


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class DailyCsv:
    """Appends to <prefix>_<YYYY-MM-DD>.csv, rolling over at midnight."""

    def __init__(self, folder: Path, prefix: str, header: list[str]):
        self.folder, self.prefix, self.header = folder, prefix, header
        self.folder.mkdir(parents=True, exist_ok=True)
        self._day = None
        self._f = None
        self._w = None

    def write(self, row: list) -> None:
        day = datetime.now().strftime("%Y-%m-%d")
        if day != self._day:
            if self._f:
                self._f.close()
            path = self.folder / f"{self.prefix}_{day}.csv"
            new = not path.exists()
            self._f = open(path, "a", newline="", encoding="utf-8")
            self._w = csv.writer(self._f)
            if new:
                self._w.writerow(self.header)
            self._day = day
        self._w.writerow(row)
        self._f.flush()

    def close(self) -> None:
        if self._f:
            self._f.close()


# ---------------- Mac activity (no extra permissions needed) ----------------

def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return ""


def parse_idle(ioreg_out: str) -> float | None:
    m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', ioreg_out)
    return round(int(m.group(1)) / 1e9, 1) if m else None


def parse_front_app(lsappinfo_out: str) -> str:
    m = re.search(r'=\s*"([^"]*)"', lsappinfo_out)
    return m.group(1) if m else ""


def parse_power(batt_out: str) -> tuple[str, int | None]:
    power = "AC" if "AC Power" in batt_out else ("battery" if "Battery Power" in batt_out else "")
    m = re.search(r"(\d+)%", batt_out)
    return power, (int(m.group(1)) if m else None)


def sample_mac() -> list:
    idle = parse_idle(_run(["ioreg", "-c", "IOHIDSystem", "-d", "4", "-r", "-k", "HIDIdleTime"]))
    asn = _run(["lsappinfo", "front"]).strip()
    app = parse_front_app(_run(["lsappinfo", "info", "-only", "name", asn])) if asn else ""
    power, pct = parse_power(_run(["pmset", "-g", "batt"]))
    return [now_iso(), f"{time.time():.0f}", idle, app.replace(",", " "), power, pct]


def mac_loop(stop: threading.Event, period: float) -> None:
    out = DailyCsv(OUT, "mac_activity", ["host_iso", "host_unix", "idle_s", "front_app", "power", "battery_pct"])
    while not stop.is_set():
        t0 = time.time()
        out.write(sample_mac())
        stop.wait(max(0.0, period - (time.time() - t0)))
    out.close()


# ---------------- Camera presence (numbers only) ----------------

CAMERA_LAST_OK = [0.0]  # updated by camera_loop, watched by main()


def list_cameras() -> list[str]:
    """Camera names macOS knows about (order is usually the OpenCV index order)."""
    out = _run(["system_profiler", "SPCameraDataType"])
    return [line.strip().rstrip(":") for line in out.splitlines()
            if line.startswith("    ") and not line.startswith("      ") and line.strip().endswith(":")]


def camera_loop(stop: threading.Event, period: float, index: int) -> None:
    import cv2  # opencv-python 4.x

    if not hasattr(cv2, "CascadeClassifier"):
        print(f"OpenCV {cv2.__version__} 没有 Haar 人脸检测器。请运行："
              '.venv/bin/pip install "opencv-python<5"', file=sys.stderr)
        return
    base = cv2.data.haarcascades
    frontal = cv2.CascadeClassifier(base + "haarcascade_frontalface_default.xml")
    profile = cv2.CascadeClassifier(base + "haarcascade_profileface.xml")
    cap = cv2.VideoCapture(index, cv2.CAP_AVFOUNDATION)
    if not cap.isOpened():
        print("摄像头打不开：检查 系统设置 → 隐私与安全性 → 摄像头 里是否允许了终端", file=sys.stderr)
        return
    out = DailyCsv(OUT, "camera", ["host_iso", "host_unix", "faces", "face_w_px", "frame_w_px", "brightness"])
    try:
        while not stop.is_set():
            t0 = time.time()
            for _ in range(3):  # drop buffered frames so the sample is current
                cap.grab()
            ok, frame = cap.read()
            if not ok:
                print("摄像头读取失败，2 秒后重连", file=sys.stderr)
                cap.release()
                stop.wait(2)
                cap = cv2.VideoCapture(index, cv2.CAP_AVFOUNDATION)
                continue
            if ok:
                CAMERA_LAST_OK[0] = time.time()
                grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                small = cv2.resize(grey, None, fx=0.5, fy=0.5)
                faces = list(frontal.detectMultiScale(small, 1.1, 5, minSize=(40, 40)))
                if not faces:
                    faces = list(profile.detectMultiScale(small, 1.1, 5, minSize=(40, 40)))
                widest = max((int(w) * 2 for (_, _, w, _) in faces), default=0)
                out.write([now_iso(), f"{time.time():.0f}", len(faces), widest,
                           grey.shape[1], round(float(grey.mean()), 1)])
                del frame, grey, small  # nothing is kept
            stop.wait(max(0.0, period - (time.time() - t0)))
    finally:
        cap.release()
        out.close()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="fmm.collect")
    ap.add_argument("--no-camera", action="store_true")
    ap.add_argument("--no-mac", action="store_true")
    ap.add_argument("--camera-index", type=int, default=0)
    ap.add_argument("--camera-period", type=float, default=5.0)
    ap.add_argument("--mac-period", type=float, default=10.0)
    args = ap.parse_args(argv)

    stop = threading.Event()
    threads = []
    if not args.no_mac:
        threads.append(threading.Thread(target=mac_loop, args=(stop, args.mac_period), daemon=True))
    if not args.no_camera:
        threads.append(threading.Thread(target=camera_loop, args=(stop, args.camera_period, args.camera_index), daemon=True))
    if not args.no_camera:
        cams = list_cameras()
        if cams:
            print("找到的摄像头（序号通常按这个顺序，用 --camera-index 选）:")
            for i, name in enumerate(cams):
                print(f"  {i}: {name}")
        print(f"当前使用 --camera-index {args.camera_index}")
    for t in threads:
        t.start()
    print(f"正在记录 → {OUT}")
    print("Mac 活动：" + ("关" if args.no_mac else f"每 {args.mac_period:g}s"),
          "· 摄像头：" + ("关" if args.no_camera else f"每 {args.camera_period:g}s（只存数字，不存画面）"))
    print("Ctrl+C 停止")
    started = time.time()
    warned = False
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(1)
            if not args.no_camera:
                last = CAMERA_LAST_OK[0] or started
                if time.time() - last > 30 and not warned:
                    print("⚠ 摄像头超过 30 秒没有新画面。如果用的是 iPhone（连续互通相机），"
                          "请 Ctrl+C 后加 --camera-index 1 重试", file=sys.stderr)
                    warned = True
                elif time.time() - last <= 30:
                    warned = False
    except KeyboardInterrupt:
        pass
    stop.set()
    for t in threads:
        t.join(timeout=10)
    return 0


if __name__ == "__main__":
    sys.exit(main())
