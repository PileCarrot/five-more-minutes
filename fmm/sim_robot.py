"""Python stand-in for the robot firmware.

Behaves like firmware/fmm_robot_c6/fmm_robot_c6.ino: same commands, same
replies, same local safety stop. Used by --sim mode and by the tests, so the
controller always talks the real protocol.
"""
from __future__ import annotations

from typing import Callable

from .protocol import format_msg, parse_line


class SimRobot:
    def __init__(self, clock: Callable[[], float], travel_s: float = 3.0):
        self.clock = clock
        self.t0 = clock()
        self.travel_s = travel_s
        self.motion = "home"
        self.motion_since = self.t0
        self.sim_phone = False
        self.phone = False
        self.hb_n = 0
        self.last_hb = self.t0
        self.out: list[str] = []
        self.beeps: list[str] = []  # patterns played, for tests

    # -- helpers --
    def _ms(self) -> int:
        return int((self.clock() - self.t0) * 1000)

    def _emit(self, mtype: str, **fields) -> None:
        self.out.append(format_msg(mtype, t=self._ms(), **fields))

    def _set_motion(self, m: str, reason: str) -> None:
        self.motion = m
        self.motion_since = self.clock()
        self._emit("motion", state=m, reason=reason)

    def _update_phone(self, src: str) -> None:
        p = self.sim_phone
        if p == self.phone:
            return
        self.phone = p
        self._emit("phone", v=int(p), src=src)
        if not p and self.motion in ("moving_away", "returning"):
            self._set_motion("stopped", "phone_removed")

    # -- interface --
    def hello(self) -> None:
        self._emit("hello", fw="sim_robot_v1", board="sim", proto=1)

    def handle_line(self, line: str) -> None:
        msg = parse_line(line)
        if msg is None:
            return
        cmd = msg.type
        if cmd == "ping":
            self._emit("pong")
        elif cmd == "status":
            self.hello()
            self._heartbeat()
        elif cmd == "go_away":
            if not self.phone:
                self._emit("nack", cmd=cmd, reason="no_phone")
            elif self.motion == "far":
                self._emit("ack", cmd=cmd)
                self._emit("motion", state="far", reason="already_far")
            elif self.motion == "moving_away":
                self._emit("ack", cmd=cmd)
            else:
                self._emit("ack", cmd=cmd)
                self._set_motion("moving_away", "cmd")
        elif cmd == "return":
            if self.motion == "home":
                self._emit("ack", cmd=cmd)
                self._emit("motion", state="home", reason="already_home")
            elif self.motion == "returning":
                self._emit("ack", cmd=cmd)
            else:
                self._emit("ack", cmd=cmd)
                self._set_motion("returning", "cmd")
        elif cmd == "stop":
            self._emit("ack", cmd=cmd)
            if self.motion in ("moving_away", "returning"):
                self._set_motion("stopped", "cmd")
        elif cmd == "beep":
            self.beeps.append(msg.get("pattern", "short"))
            self._emit("ack", cmd=cmd)
        elif cmd == "sim_phone":
            self.sim_phone = msg.get("v") == "1"
            self._emit("ack", cmd=cmd)
            self._update_phone("sim")
        else:
            self._emit("nack", cmd=cmd, reason="unknown")

    def _heartbeat(self) -> None:
        self._emit("hb", n=self.hb_n, motion=self.motion, phone=int(self.phone),
                   sw=0, btn=0, sim=int(self.sim_phone), heap=0)
        self.hb_n += 1

    def tick(self) -> None:
        now = self.clock()
        if now - self.motion_since >= self.travel_s:
            if self.motion == "moving_away":
                self._set_motion("far", "arrived")
            elif self.motion == "returning":
                self._set_motion("home", "arrived")
        if now - self.last_hb >= 1.0:
            self.last_hb = now
            self._heartbeat()

    def drain(self) -> list[str]:
        out, self.out = self.out, []
        return out
