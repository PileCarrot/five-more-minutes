"""Session state machine (runs on the Mac).

    idle --phone on--> grace --grace_s--> departing --robot far--> focus
      ^                  |                    |                      |
      |            phone off (early)    phone off (early)      focus_s elapsed
      |                  v                    v                      v
      +------------ interrupted <-------------+               returning
      |                                                              |
      +-- phone off <-- done <-------------- robot home -------------+

  stop (web)  -> stopped from any state; reset -> idle.

The controller only talks to the robot through protocol lines (send) and only
learns about the world through protocol messages (handle_msg). It never reads
the clock itself: the caller passes the clock in, so tests can run instantly.
"""
from __future__ import annotations

import itertools
from datetime import datetime
from typing import Callable

from .protocol import Msg, format_msg

STATE_LABELS = {
    "idle": "Idle: waiting for the phone",
    "grace": "Five more minutes",
    "departing": "Departing: taking the phone away",
    "focus": "Focus",
    "returning": "Returning",
    "done": "Done: phone is back",
    "interrupted": "Phone taken early",
    "stopped": "Stopped",
}

ACTIVE = {"grace", "departing", "focus", "returning"}
# reasons the board stops by itself (anti-fall IR / anti-collision ToF) -> page note
GUARD_NOTES = {"edge": "Desk edge ahead: the robot stopped itself", "obstacle": "Obstacle ahead: the robot stopped itself"}


class Controller:
    def __init__(self, cfg: dict, timing: dict, send: Callable[[str], None], log,
                 clock: Callable[[], float], on_beep: Callable[[str], None] | None = None):
        self.cfg = cfg
        self.timing = timing
        self._send_raw = send
        self.log = log
        self.clock = clock
        self.on_beep = on_beep
        self.on_session: Callable[[dict], None] | None = None
        self.state = "idle"
        self.state_since = clock()
        self.deadline: float | None = None
        self.phone = False
        self.motion = "unknown"
        self.note = ""
        self.session: dict | None = None
        self._ids = itertools.count(1)
        self._return_sent = False
        self.completed = 0
        self.nudges = 0
        self.reminders = 0
        self.reminder: dict | None = None

    # ---------------- helpers ----------------
    def send(self, mtype: str, **fields) -> None:
        line = format_msg(mtype, **fields)
        try:
            self._send_raw(line)
            self.log.event("tx", mtype, line, self.state)
        except Exception as e:
            self.log.event("sys", "error", f"send failed: {line} ({e})", self.state)

    def beep(self, pattern: str) -> None:
        if not pattern:
            return
        self.send("beep", pattern=pattern)
        if self.on_beep:
            self.on_beep(pattern)

    def _set(self, state: str, why: str, duration: float | None = None) -> None:
        old = self.state
        self.state = state
        self.state_since = self.clock()
        self.deadline = self.state_since + duration if duration is not None else None
        self.log.event("sys", "state", f"{old} -> {state} ({why})", state)

    def _start_session(self) -> None:
        self.session = {
            "session_id": f"{datetime.now():%Y%m%d-%H%M%S}-{next(self._ids)}",
            "start_iso": datetime.now().astimezone().isoformat(timespec="seconds"),
            "grace_target_s": self.timing["grace_s"],
            "focus_target_s": self.timing["focus_s"],
            "_t_start": self.clock(),
            "_t_focus": None,
            "_t_depart": None,
        }
        self._return_sent = False

    def _end_session(self, outcome: str, note: str = "") -> None:
        s = self.session
        if not s:
            return
        now = self.clock()
        t_focus = s.pop("_t_focus")
        t_start = s.pop("_t_start")
        t_depart = s.pop("_t_depart")
        s["grace_used_s"] = round((t_depart if t_depart else now) - t_start, 1)
        focus_end = s.pop("_t_focus_end", None) or now
        s["focus_actual_s"] = round(focus_end - t_focus, 1) if t_focus else 0
        s["end_iso"] = datetime.now().astimezone().isoformat(timespec="seconds")
        s["outcome"] = outcome
        s["note"] = note
        self.log.session(s)
        if self.on_session:
            self.on_session(s)
        self.log.event("sys", "session", f"{s['session_id']} {outcome} "
                       f"focus={s['focus_actual_s']}s/{s['focus_target_s']}s", self.state)
        if outcome == "completed":
            self.completed += 1
        self.session = None

    # ---------------- inputs ----------------
    def handle_msg(self, msg: Msg) -> None:
        if msg.type == "phone":
            self._on_phone(msg.get("v") == "1", msg.get("src", ""))
        elif msg.type == "motion":
            self._on_motion(msg.get("state", "unknown"), msg.get("reason", ""))
        elif msg.type == "hb":
            m = msg.get("motion")
            if m:
                self.motion = m
            p = msg.get("phone")
            if p in ("0", "1") and (p == "1") != self.phone:
                # missed an edge (e.g. connected mid-way): resync from heartbeat
                self.log.event("sys", "resync", f"phone={p} from heartbeat", self.state)
                self._on_phone(p == "1", "hb")
        elif msg.type == "nack":
            self.log.event("sys", "warning", f"robot refused {msg.get('cmd')}: "
                           f"{msg.get('reason')}", self.state)
            if msg.get("cmd") == "go_away" and self.state == "departing":
                self._end_session("failed", f"go_away refused: {msg.get('reason')}")
                self._set("stopped", "robot refused to move")
                self.note = f"Robot refused to leave ({msg.get('reason')})"

    def _on_phone(self, on: bool, src: str) -> None:
        if on == self.phone:
            return
        self.phone = on
        st = self.state
        if on:
            if st in ("idle", "interrupted", "done"):
                self.note = ""
                self._start_session()
                self._set("grace", f"phone placed ({src})", self.timing["grace_s"])
            return
        # phone taken away
        if st == "grace":
            self._end_session("cancelled_in_grace")
            if self.cfg["early_removal"]["beep_in_grace"]:
                self.beep(self.cfg["early_removal"]["beep"])
            self.note = "Phone taken before the five minutes were up"
            self._set("interrupted", "phone taken during grace")
        elif st in ("departing", "focus"):
            self.send("stop")  # the robot already stops by itself; this is a backup
            if self.session and self.session.get("_t_focus"):
                self.session["_t_focus_end"] = self.clock()
            self._end_session("interrupted", f"phone taken during {st}")
            self.beep(self.cfg["early_removal"]["beep"])
            self.note = "Focus ended early: phone was taken"
            self._set("interrupted", f"phone taken during {st}")
        elif st == "returning":
            self.send("stop")
            self._end_session("completed", "phone taken while returning")
            self._set("idle", "phone taken while returning (focus already complete)")
        elif st == "done":
            self._set("idle", "phone collected")

    def _on_motion(self, m: str, reason: str) -> None:
        self.motion = m
        if self.state == "departing" and m == "far":
            if self.session:
                self.session["_t_focus"] = self.clock()
            self._set("focus", "robot arrived far end", self.timing["focus_s"])
        elif self.state == "returning" and m == "home":
            self._end_session("completed")
            self.beep(self.cfg["sounds"]["done"])
            self._set("done", "robot back home")
        elif m == "stopped" and reason in GUARD_NOTES and self.state in ("departing", "returning"):
            # the board stopped itself at a desk edge / obstacle: don't wait for the timeout
            self.log.event("sys", "guard", f"robot stopped: {reason} while {self.state}", self.state)
            if self.state == "departing":
                self._end_session("failed", f"robot guard: {reason}")
            else:  # focus was already complete
                self._end_session("completed", f"robot guard on the way back: {reason}")
            self.beep(self.cfg["early_removal"]["beep"])
            self.note = GUARD_NOTES[reason]
            self._set("stopped", f"robot guard: {reason}")

    def on_phone_event(self, fields: dict) -> None:
        """iPhone reported something (Shortcuts automation). Opening a distracting app
        while idle -> the robot gives a short prompt: "five more minutes, then start?"
        During focus -> sad beep (the phone was taken off the dock elsewhere)."""
        if fields.get("type") != "app_open":
            return
        app = str(fields.get("app", "?"))
        if self.state in ("idle", "interrupted", "done"):
            self.beep(self.cfg["sounds"]["grace_end"])
            self.note = f"You just opened {app}: put the phone down? Five more minutes, then start."
            self.nudges += 1
            self.log.event("sys", "nudge", f"app_open {app} while {self.state}", self.state)
        elif self.state in ("focus", "departing"):
            self.beep(self.cfg["early_removal"]["beep"])
            self.note = f"Opened {app} during focus"
            self.log.event("sys", "nudge", f"app_open {app} during {self.state}", self.state)

    def remind(self, kind: str, message: str) -> None:
        """Sitting / water reminder (from fmm.wellbeing). Short beep on the robot and
        the Mac, a note on the dashboard and its own expression on the face page."""
        self.reminders += 1
        self.reminder = {"kind": kind, "at": self.clock()}
        self.note = message
        self.beep(self.cfg["sounds"]["grace_end"])
        self.log.event("sys", "remind", kind, self.state)

    def action(self, name: str) -> None:
        """Buttons on the web page (phone buttons are handled by the app)."""
        self.log.event("ui", "action", name, self.state)
        if name == "stop":
            self.send("stop")
            if self.state in ACTIVE:
                if self.session and self.session.get("_t_focus"):
                    self.session["_t_focus_end"] = self.clock()
                self._end_session("stopped", f"stop pressed during {self.state}")
            self.note = "Stopped by hand"
            self._set("stopped", "stop pressed")
        elif name == "reset":
            if self.state in ACTIVE:
                self._end_session("reset")
            self.note = ""
            self._set("idle", "reset")
            if self.phone:  # phone still on the dock: start fresh
                self._start_session()
                self._set("grace", "reset with phone present", self.timing["grace_s"])
        elif name == "recall":
            self.send("return")
        elif name == "ok":  # reminder acknowledged
            if self.reminder:
                self.log.event("sys", "remind_ok", self.reminder["kind"], self.state)
            self.reminder = None
            self.note = ""

    # ---------------- time ----------------
    def tick(self) -> None:
        now = self.clock()
        if self.state == "grace" and now >= self.deadline:
            if self.session:
                self.session["_t_depart"] = now
            self.beep(self.cfg["sounds"]["grace_end"])
            self.send("go_away")
            self._set("departing", "grace over", self.timing["move_timeout_s"])
        elif self.state == "focus" and now >= self.deadline:
            if self.session:
                self.session["_t_focus_end"] = now
            self.send("return")
            self._set("returning", "focus time over", self.timing["move_timeout_s"])
        elif self.state in ("departing", "returning") and now >= self.deadline:
            self.send("stop")
            if self.state == "departing":
                self._end_session("failed", "move timeout")
            else:
                self._end_session("completed", "return timeout")
            self.note = "Robot did not arrive in time: stopped"
            self._set("stopped", "move timeout")
        elif self.state == "interrupted":
            er = self.cfg["early_removal"]
            if (er["after"] == "return_home" and not self._return_sent
                    and self.motion not in ("home", "returning")
                    and now - self.state_since >= er["return_delay_s"]):
                self._return_sent = True
                self.send("return")

    # ---------------- output ----------------
    def snapshot(self) -> dict:
        now = self.clock()
        remaining = max(0.0, self.deadline - now) if self.deadline is not None else None
        total = None
        if self.state == "grace":
            total = self.timing["grace_s"]
        elif self.state == "focus":
            total = self.timing["focus_s"]
        return {
            "state": self.state,
            "label": STATE_LABELS.get(self.state, self.state),
            "remaining_s": None if self.state not in ("grace", "focus") else round(remaining, 1),
            "total_s": total,
            "in_state_s": round(now - self.state_since, 1),
            "phone": self.phone,
            "motion": self.motion,
            "note": self.note,
            "session_id": self.session["session_id"] if self.session else None,
            "completed_sessions": self.completed,
            "nudges": self.nudges,
            "reminders": self.reminders,
            "reminder": self._active_reminder(now),
            "timing": self.timing,
        }

    def _active_reminder(self, now: float) -> str | None:
        r = self.reminder
        show = self.cfg.get("_wellbeing", {}).get("show_s", 60)
        if r and now - r["at"] < show:
            return r["kind"]
        return None
