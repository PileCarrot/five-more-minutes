"""Sitting and water reminders (software only, no new hardware).

Presence comes from the Mac's keyboard/mouse idle time (the same `HIDIdleTime`
the collector logs). The user counts as sitting while the Mac has been used in
the last `break_idle_s` seconds; a gap at least that long counts as a break
(stood up) and resets the sitting timer.

Rules (all in config.json under "wellbeing"):
  * stand: after `sit_limit_s` of continuous sitting, remind to stand up and walk;
    repeat every `repeat_s` until a break is seen.
  * water: every `water_every_s` of sitting time, remind to drink water.
  * no reminders during departing / focus / returning: the robot does not break a
    focus block. A reminder that falls due then waits and is given when it ends.

The class is pure (clock and idle seconds are passed in), so it is unit-tested
with a fake clock; `sample_idle()` reads the real value on macOS.
"""
from __future__ import annotations

import re
import subprocess

QUIET_STATES = {"departing", "focus", "returning"}

MESSAGES = {
    "stand": "You've been sitting a while: stand up and walk for a few minutes",
    "water": "Time for some water",
}


def sample_idle() -> float | None:
    """Seconds since the last keyboard/mouse input on this Mac (None if unknown)."""
    try:
        out = subprocess.run(["ioreg", "-c", "IOHIDSystem", "-d", "4", "-r", "-k", "HIDIdleTime"],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return None
    m = re.search(r'"HIDIdleTime"\s*=\s*(\d+)', out)
    return int(m.group(1)) / 1e9 if m else None


class Wellbeing:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.sit_start: float | None = None   # start of the current sitting stretch
        self.last_t: float | None = None
        self.sat_s = 0.0                       # sitting time since the last water reminder
        self.next_stand: float | None = None   # when the next stand reminder is due
        self.pending: list[str] = []           # due during focus, given afterwards
        self.breaks = 0

    def update(self, now: float, idle_s: float | None, state: str) -> list[str]:
        """Feed one sample; returns the reminders to give now ("stand", "water")."""
        due: list[str] = []
        c = self.cfg
        if idle_s is None:
            self.last_t = now
            return due
        sitting = idle_s < c["break_idle_s"]
        if not sitting:
            if self.sit_start is not None:
                self.breaks += 1
            self.sit_start = None
            self.next_stand = None
            self.pending = [p for p in self.pending if p != "stand"]
        else:
            if self.sit_start is None:
                # sitting started when the idle period ended
                self.sit_start = now - idle_s
                self.next_stand = self.sit_start + c["sit_limit_s"]
            if self.last_t is not None:
                self.sat_s += now - self.last_t
            if now >= self.next_stand:
                due.append("stand")
                self.next_stand = now + c["repeat_s"]
            if self.sat_s >= c["water_every_s"]:
                due.append("water")
                self.sat_s = 0.0
        self.last_t = now
        if state in QUIET_STATES:
            for d in due:
                if d not in self.pending:
                    self.pending.append(d)
            return []
        out, self.pending = self.pending + [d for d in due if d not in self.pending], []
        return out

    def sitting_s(self, now: float) -> float:
        return 0.0 if self.sit_start is None else max(0.0, now - self.sit_start)
