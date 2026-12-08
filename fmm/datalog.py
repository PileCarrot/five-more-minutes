"""CSV logging. Real hardware runs go to data/real/, simulator runs to data/sim/.

Per run (one start of the program):
  data/<mode>/<YYYY-MM-DD>/events_<HHMMSS>.csv   protocol traffic + state changes
  data/<mode>/<YYYY-MM-DD>/sensors_<HHMMSS>.csv  hb / sensor lines from the board
Across runs:
  data/<mode>/sessions.csv                       one row per focus session
"""
from __future__ import annotations

import csv
import json
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path

from .protocol import Msg

SESSION_FIELDS = [
    "session_id", "mode", "start_iso", "end_iso", "outcome",
    "grace_target_s", "grace_used_s", "focus_target_s", "focus_actual_s", "note",
]


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


class DataLog:
    def __init__(self, root: Path, mode: str):
        self.mode = mode
        self.root = Path(root) / mode
        stamp = datetime.now()
        self.run_dir = self.root / stamp.strftime("%Y-%m-%d")
        self.run_dir.mkdir(parents=True, exist_ok=True)
        rid = stamp.strftime("%H%M%S")
        self.events_path = self.run_dir / f"events_{rid}.csv"
        self.sensors_path = self.run_dir / f"sensors_{rid}.csv"
        self.sessions_path = self.root / "sessions.csv"
        self._lock = threading.Lock()
        self.recent: deque = deque(maxlen=200)

        self._ev_f = open(self.events_path, "w", newline="", encoding="utf-8")
        self._ev = csv.writer(self._ev_f)
        self._ev.writerow(["host_iso", "host_unix", "direction", "type", "device_t_ms", "state", "text"])
        self._se_f = open(self.sensors_path, "w", newline="", encoding="utf-8")
        self._se = csv.writer(self._se_f)
        self._se.writerow(["host_iso", "host_unix", "device_t_ms", "type", "data_json"])
        new_sessions = not self.sessions_path.exists()
        self._ss_f = open(self.sessions_path, "a", newline="", encoding="utf-8")
        self._ss = csv.DictWriter(self._ss_f, fieldnames=SESSION_FIELDS)
        if new_sessions:
            self._ss.writeheader()
            self._ss_f.flush()

    def event(self, direction: str, mtype: str, text: str, state: str = "",
              device_t: int | None = None) -> None:
        """direction: rx (from board), tx (to board), sys (controller), ui (web)."""
        iso = now_iso()
        with self._lock:
            self._ev.writerow([iso, f"{time.time():.3f}", direction, mtype,
                               "" if device_t is None else device_t, state, text])
            self._ev_f.flush()
            self.recent.append({"time": iso[11:23], "dir": direction, "type": mtype,
                                "state": state, "text": text})

    def sensor(self, msg: Msg) -> None:
        data = {k: v for k, v in msg.fields.items() if k != "t"}
        with self._lock:
            self._se.writerow([now_iso(), f"{time.time():.3f}", msg.get("t", ""), msg.type,
                               json.dumps(data, ensure_ascii=False)])
            self._se_f.flush()

    def session(self, rec: dict) -> None:
        row = {k: rec.get(k, "") for k in SESSION_FIELDS}
        row["mode"] = self.mode
        with self._lock:
            self._ss.writerow(row)
            self._ss_f.flush()

    def paths(self) -> dict:
        return {"events": str(self.events_path), "sensors": str(self.sensors_path),
                "sessions": str(self.sessions_path)}

    def close(self) -> None:
        with self._lock:
            for f in (self._ev_f, self._se_f, self._ss_f):
                try:
                    f.close()
                except Exception:
                    pass
