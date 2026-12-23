"""Wires transport, controller, log and web server together.

One main-loop thread owns the controller. Serial reader and web handlers only
put items on a queue, so no locking is needed inside the controller.
"""
from __future__ import annotations

import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

from .controller import Controller
from .datalog import DataLog
from .parcel import FocusLog, ParcelReader, server_command
from .protocol import SENSOR_TYPES, format_msg, parse_line
from .transports import SerialTransport, SimTransport, TcpTransport
from .wellbeing import MESSAGES, Wellbeing, sample_idle

MAC_SOUNDS = {
    "sad": "/System/Library/Sounds/Funk.aiff",
    "happy": "/System/Library/Sounds/Glass.aiff",
    "short": "/System/Library/Sounds/Tink.aiff",
}


class App:
    def __init__(self, cfg: dict, mode: str, port: str = "", fast: bool = False,
                 root: Path | None = None, clock=time.monotonic):
        self.cfg = cfg
        self.mode = mode
        self.clock = clock
        self.timing = dict(cfg["fast_timing"] if fast else cfg["timing"])
        self.fast = fast
        root = Path(root or ".")
        self.log = DataLog(root / cfg["data_dir"], "sim" if mode == "sim" else "real")
        if mode == "sim":
            self.transport = SimTransport(clock, cfg["sim"]["travel_s"])
        elif mode == "wifi":
            host, _, tport = port.partition(":")
            self.transport = TcpTransport(host, int(tport or 3333))
        else:
            self.transport = SerialTransport(port, cfg["serial"]["baud"])
        self.q: queue.Queue = queue.Queue()
        self.well_cfg = dict(cfg["fast_wellbeing"] if fast else cfg["wellbeing"])
        cfg["_wellbeing"] = self.well_cfg
        self.well = Wellbeing(self.well_cfg)
        self.ctrl = Controller(cfg, self.timing, self.transport.send, self.log, clock,
                               on_beep=self._mac_sound)
        self.task = ""  # what the user is focusing on, picked on the phone
        self.parcel = ParcelReader(server_command(root))
        self.focus_log = FocusLog(root / cfg["data_dir"] / "private" / "focus_by_task.csv")
        self.ctrl.on_session = lambda s: self.focus_log.add(
            s, self.task, mode + ("-fast" if fast else ""))
        self._snap_lock = threading.Lock()
        self._snap: dict = {}
        self._stop = threading.Event()
        self.last_hb: dict = {}

    # ---- inputs from other threads ----
    def on_line(self, line: str) -> None:
        self.q.put(("line", line))

    def enqueue_action(self, name: str) -> None:
        self.q.put(("action", name))

    def enqueue_task(self, title: str) -> None:
        self.q.put(("task", title))

    def enqueue_phone_event(self, fields: dict) -> None:
        """From the iPhone (Shortcuts automation or the phone web page)."""
        self.q.put(("phone_event", fields))

    def enqueue_idle(self, idle_s: float | None) -> None:
        """Mac keyboard/mouse idle seconds (sampler thread, or tests)."""
        self.q.put(("idle", idle_s))

    def _idle_loop(self) -> None:
        while not self._stop.wait(self.well_cfg["sample_s"]):
            self.enqueue_idle(sample_idle())

    # ---- main loop ----
    def start(self) -> None:
        self.log.event("sys", "start", f"mode={self.mode} fast={self.fast} timing={self.timing}",
                       self.ctrl.state)
        self.transport.start(self.on_line)
        if self.well_cfg.get("enabled") and sys.platform == "darwin":
            threading.Thread(target=self._idle_loop, daemon=True).start()

    def step(self) -> None:
        """Process everything queued, then advance time. Safe to call in tests."""
        self.transport.poll()
        while True:
            try:
                kind, item = self.q.get_nowait()
            except queue.Empty:
                break
            if kind == "line":
                self._handle_line(item)
            elif kind == "idle":
                for r in self.well.update(self.clock(), item, self.ctrl.state):
                    self.ctrl.remind(r, MESSAGES[r])
            elif kind == "task":
                # the title is personal: log only that it changed
                self.task = item
                self.log.event("ui", "task", "set" if item else "cleared", self.ctrl.state)
            elif kind == "phone_event":
                self._handle_phone_event(item)
            else:
                self._handle_action(item)
        self.ctrl.tick()
        self._publish()

    def run_forever(self) -> None:
        self.start()
        while not self._stop.is_set():
            self.step()
            time.sleep(0.05)

    def shutdown(self) -> None:
        self._stop.set()
        self.transport.close()
        self.log.close()

    def _handle_line(self, line: str) -> None:
        msg = parse_line(line)
        if msg is None:
            return
        if msg.type in SENSOR_TYPES:
            self.log.sensor(msg)
            if msg.type == "hb":
                self.last_hb = dict(msg.fields)
        elif msg.type == "_link":
            self.log.event("sys", "link", line, self.ctrl.state)
        else:
            self.log.event("rx", msg.type, line, self.ctrl.state, msg.get_int("t"))
        self.ctrl.handle_msg(msg)

    def _handle_action(self, name: str) -> None:
        if name in ("phone_on", "phone_off"):
            # Simulated phone goes through the robot, exactly like a real switch.
            line = format_msg("sim_phone", v=1 if name == "phone_on" else 0)
            self.log.event("ui", "action", name, self.ctrl.state)
            try:
                self.transport.send(line)
                self.log.event("tx", "sim_phone", line, self.ctrl.state)
            except Exception as e:
                self.log.event("sys", "error", f"send failed: {e}", self.ctrl.state)
        elif name in ("stop", "reset", "recall", "ok"):
            self.ctrl.action(name)

    def _handle_phone_event(self, fields: dict) -> None:
        """e.g. {"type": "app_open", "app": "bilibili"} sent by an iPhone Shortcut."""
        line = format_msg("iphone", **{k: v for k, v in fields.items() if k.isidentifier()})
        self.log.event("rx", "iphone", line, self.ctrl.state)
        self.ctrl.on_phone_event(fields)

    def _mac_sound(self, pattern: str) -> None:
        if not self.cfg["sounds"].get("mac_sound") or sys.platform != "darwin":
            return
        path = MAC_SOUNDS.get(pattern)
        if path:
            try:
                subprocess.Popen(["afplay", path])
            except Exception:
                pass

    # ---- state for the web page ----
    def _publish(self) -> None:
        s = self.ctrl.snapshot()
        s["mode"] = self.mode
        s["task"] = self.task
        s["fast"] = self.fast
        s["link"] = self.transport.info()
        s["last_hb"] = self.last_hb
        s["sitting_s"] = round(self.well.sitting_s(self.clock()))
        s["paths"] = self.log.paths()
        s["events"] = list(self.log.recent)[-60:]
        with self._snap_lock:
            self._snap = s

    def snapshot(self) -> dict:
        with self._snap_lock:
            return dict(self._snap)
