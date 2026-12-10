"""Hand-gesture control: camera -> MediaPipe Hands -> controller action.

Runs next to the controller (`python -m fmm ...`) and talks to it only through
the same web API the page uses (POST /api/action), so the controller, the
protocol and the firmware are unchanged.

    .venv/bin/python -m fmm.gesture                        # Mac camera (see --list)
    .venv/bin/python -m fmm.gesture --camera-index 1       # built-in camera if index 0 is the iPhone
    .venv/bin/python -m fmm.gesture --source http://fmm-cam.local/stream   # XIAO camera node
    .venv/bin/python -m fmm.gesture --preview --dry-run    # try gestures without moving anything

Gestures (held for --hold seconds, then a --cooldown pause):
    open palm   -> stop     (robot halts, session recorded as stopped)
    V sign      -> recall   (robot comes back to the dock)
    thumbs up   -> reset    (ready for the next session)

Every recognised gesture is logged to data/real/gesture/gestures_<date>.csv with
the time from first sight to the HTTP reply, so latency can be reported.
Frames are analysed in memory only; no image is saved.

Needs: pip install "mediapipe==0.10.21"  (brings opencv-contrib-python, numpy<2).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

DEFAULT_MAP = {"open_palm": "stop", "v_sign": "recall", "thumbs_up": "reset"}

# MediaPipe hand landmark indices
WRIST = 0
THUMB = (1, 2, 3, 4)          # CMC, MCP, IP, TIP
FINGERS = {                   # MCP, PIP, DIP, TIP
    "index": (5, 6, 7, 8),
    "middle": (9, 10, 11, 12),
    "ring": (13, 14, 15, 16),
    "pinky": (17, 18, 19, 20),
}


def _d(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def finger_states(pts: list[tuple[float, float]]) -> dict[str, bool]:
    """pts: 21 (x, y) landmarks in image coordinates (y down). Extended = the tip is
    clearly farther from the wrist than the middle joint (works at any hand angle)."""
    w = pts[WRIST]
    out = {}
    for name, (mcp, pip, _dip, tip) in FINGERS.items():
        out[name] = _d(w, pts[tip]) > 1.15 * _d(w, pts[pip])
    # thumb: tip far from the palm (index MCP) compared with the thumb's own joint
    _cmc, t_mcp, t_ip, t_tip = THUMB
    out["thumb"] = _d(pts[t_tip], pts[17]) > 1.1 * _d(pts[t_ip], pts[17]) and \
        _d(pts[t_tip], pts[5]) > 0.6 * _d(pts[5], pts[17])
    return out


def classify(pts: list[tuple[float, float]]) -> str | None:
    """Return 'open_palm', 'v_sign', 'thumbs_up' or None."""
    if len(pts) != 21:
        return None
    s = finger_states(pts)
    four = [s["index"], s["middle"], s["ring"], s["pinky"]]
    if all(four) and s["thumb"]:
        return "open_palm"
    if s["index"] and s["middle"] and not s["ring"] and not s["pinky"]:
        return "v_sign"
    if s["thumb"] and not any(four):
        # thumb tip above the rest of the hand (image y grows downwards)
        if pts[4][1] < min(p[1] for i, p in enumerate(pts) if i != 4 and i not in (2, 3)):
            return "thumbs_up"
    return None


class Debouncer:
    """A gesture fires once after being seen continuously for `hold` s, then waits
    `cooldown` s before anything can fire again."""

    def __init__(self, hold: float = 0.8, cooldown: float = 3.0, grace: float = 0.25):
        self.hold, self.cooldown, self.grace = hold, cooldown, grace
        self.current: str | None = None
        self.since = 0.0
        self.last_seen = 0.0
        self.blocked_until = 0.0

    def update(self, g: str | None, now: float) -> tuple[str, float] | None:
        """Returns (gesture, first_seen_time) when a gesture fires."""
        if now < self.blocked_until:
            return None
        if g is None:
            if self.current and now - self.last_seen > self.grace:  # tolerate a dropped frame
                self.current = None
            return None
        if g != self.current:
            self.current, self.since = g, now
        self.last_seen = now
        if now - self.since >= self.hold:
            fired = (g, self.since)
            self.current, self.blocked_until = None, now + self.cooldown
            return fired
        return None


def send_action(base: str, action: str, token: str = "", timeout: float = 2.0) -> int:
    url = base.rstrip("/") + "/api/action" + (f"?k={token}" if token else "")
    req = urllib.request.Request(url, data=json.dumps({"action": action}).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        return urllib.request.urlopen(req, timeout=timeout).status
    except urllib.error.HTTPError as e:
        return e.code
    except OSError:
        return 0


class GestureLog:
    def __init__(self, folder: Path):
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / f"gestures_{datetime.now():%Y-%m-%d}.csv"
        new = not self.path.exists()
        self.f = open(self.path, "a", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        if new:
            self.w.writerow(["iso_time", "unix_time", "source", "gesture", "action",
                             "hold_s", "http_status", "first_seen_to_reply_ms"])
            self.f.flush()

    def row(self, source, gesture, action, hold, status, latency_ms):
        self.w.writerow([datetime.now().isoformat(timespec="milliseconds"), f"{time.time():.3f}",
                         source, gesture, action, f"{hold:.2f}", status, f"{latency_ms:.0f}"])
        self.f.flush()


def open_source(source: str, camera_index: int):
    import cv2
    if source:
        return cv2.VideoCapture(source)  # MJPEG over HTTP (XIAO camera node) or a file
    return cv2.VideoCapture(camera_index, cv2.CAP_AVFOUNDATION)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="hand gestures -> Five More Minutes actions")
    ap.add_argument("--camera-index", type=int, default=0)
    ap.add_argument("--source", default="", help="stream URL instead of a local camera, "
                    "e.g. http://fmm-cam.local/stream (XIAO ESP32-S3 Sense)")
    ap.add_argument("--controller", default="http://127.0.0.1:8765", help="controller web address")
    ap.add_argument("--token", default="", help="LAN token if the controller runs with --lan "
                    "(default: data/private/lan_token.txt when it exists)")
    ap.add_argument("--hold", type=float, default=0.8)
    ap.add_argument("--cooldown", type=float, default=3.0)
    ap.add_argument("--fps", type=float, default=10.0, help="frames analysed per second")
    ap.add_argument("--preview", action="store_true", help="show the camera with landmarks")
    ap.add_argument("--dry-run", action="store_true", help="recognise and log, but send nothing")
    ap.add_argument("--list", action="store_true", help="list cameras and exit")
    args = ap.parse_args(argv)

    if args.list:
        from .collect import list_cameras
        for i, name in enumerate(list_cameras()):
            print(i, name)
        return 0

    try:
        import cv2
        import mediapipe as mp
    except ImportError as e:
        print(f"missing dependency ({e}). Install: .venv/bin/pip install \"mediapipe==0.10.21\"")
        return 1

    token = args.token
    tok_file = ROOT / "data" / "private" / "lan_token.txt"
    if not token and tok_file.exists():
        token = tok_file.read_text().strip()

    cap = open_source(args.source, args.camera_index)
    if not cap.isOpened():
        print("could not open the camera / stream:", args.source or f"index {args.camera_index}")
        return 1
    source_name = args.source or f"camera{args.camera_index}"
    log = GestureLog(ROOT / "data" / "real" / "gesture")
    deb = Debouncer(args.hold, args.cooldown)
    hands = mp.solutions.hands.Hands(max_num_hands=1, model_complexity=0,
                                     min_detection_confidence=0.6, min_tracking_confidence=0.5)
    draw = mp.solutions.drawing_utils
    print(f"gesture control on {source_name} -> {args.controller}"
          f"{' (dry run)' if args.dry_run else ''}; log: {log.path}")
    print("open palm = stop, V sign = recall, thumbs up = reset. Ctrl+C to quit.")

    period = 1.0 / max(args.fps, 1.0)
    last = 0.0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                time.sleep(0.2)
                if args.source:  # stream dropped: reconnect
                    cap.release()
                    cap = open_source(args.source, args.camera_index)
                continue
            now = time.monotonic()
            if now - last < period:
                continue
            last = now
            frame = cv2.flip(frame, 1) if not args.source else frame
            h, w = frame.shape[:2]
            res = hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            g = None
            if res.multi_hand_landmarks:
                lm = res.multi_hand_landmarks[0]
                g = classify([(p.x * w, p.y * h) for p in lm.landmark])
                if args.preview:
                    draw.draw_landmarks(frame, lm, mp.solutions.hands.HAND_CONNECTIONS)
            fired = deb.update(g, now)
            if fired:
                gesture, first_seen = fired
                action = DEFAULT_MAP[gesture]
                status = 0 if args.dry_run else send_action(args.controller, action, token)
                lat = (time.monotonic() - first_seen) * 1000
                log.row(source_name, gesture, action, args.hold, status, lat)
                print(f"{datetime.now():%H:%M:%S} {gesture:9s} -> {action:6s} "
                      f"http={status or '-'} {lat:.0f} ms")
            if args.preview:
                cv2.putText(frame, g or "-", (12, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 255, 255), 2)
                cv2.imshow("fmm gesture", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        pass
    finally:
        cap.release()
        hands.close()
        if args.preview:
            cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    sys.exit(main())
