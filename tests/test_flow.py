"""End-to-end tests: App + Controller + SimRobot over the real line protocol,
with a fake clock so a 25-minute focus session runs in milliseconds.

    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fmm import config  # noqa: E402
from fmm.app import App  # noqa: E402
from fmm.protocol import format_msg, parse_line  # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class Harness:
    def __init__(self, timing=None, **overrides):
        self.tmp = Path(tempfile.mkdtemp())
        cfg = config.load(None)
        cfg["sounds"]["mac_sound"] = False
        cfg["sim"]["travel_s"] = 3.0
        cfg["fast_wellbeing"]["enabled"] = False  # no real Mac idle sampling in tests
        if timing:
            cfg["fast_timing"].update(timing)
        for k, v in overrides.items():
            cfg[k].update(v)
        self.clock = FakeClock()
        self.app = App(cfg, "sim", fast=True, root=self.tmp, clock=self.clock)
        self.app.start()
        self.app.step()

    @property
    def state(self):
        return self.app.ctrl.state

    @property
    def robot(self):
        return self.app.transport.robot

    def act(self, name):
        self.app.enqueue_action(name)
        self.app.step()

    def run(self, seconds, dt=0.1):
        steps = int(round(seconds / dt))
        for _ in range(steps):
            self.clock.t += dt
            self.app.step()

    def sessions(self):
        with open(self.app.log.sessions_path, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def close(self):
        self.app.shutdown()
        shutil.rmtree(self.tmp, ignore_errors=True)


class ProtocolTest(unittest.TestCase):
    def test_roundtrip(self):
        line = format_msg("motion", t=12, state="far", reason="arrived")
        self.assertEqual(line, "motion,t=12,state=far,reason=arrived")
        m = parse_line(line)
        self.assertEqual(m.type, "motion")
        self.assertEqual(m.get("state"), "far")
        self.assertEqual(m.get_int("t"), 12)

    def test_noise_is_text(self):
        self.assertEqual(parse_line("ESP-ROM:esp32c6-20220919").type, "text")
        self.assertIsNone(parse_line("   "))

    def test_values_are_sanitised(self):
        self.assertEqual(format_msg("x", note="a,b"), "x,note=a;b")


class FlowTest(unittest.TestCase):
    def setUp(self):
        # fast timing: grace 5 s, focus 10 s; robot travel 3 s
        self.h = Harness()

    def tearDown(self):
        self.h.close()

    def test_full_session(self):
        h = self.h
        self.assertEqual(h.state, "idle")
        h.act("phone_on")
        self.assertEqual(h.state, "grace")
        h.run(4.9)
        self.assertEqual(h.state, "grace")
        h.run(0.3)
        self.assertEqual(h.state, "departing")
        self.assertIn("short", h.robot.beeps)
        self.assertEqual(h.robot.motion, "moving_away")
        h.run(3.1)
        self.assertEqual(h.state, "focus")
        self.assertEqual(h.robot.motion, "far")
        snap = h.app.snapshot()
        self.assertLessEqual(snap["remaining_s"], 10)
        h.run(10.1)
        self.assertEqual(h.state, "returning")
        h.run(3.1)
        self.assertEqual(h.state, "done")
        self.assertEqual(h.robot.motion, "home")
        self.assertIn("happy", h.robot.beeps)
        h.act("phone_off")
        self.assertEqual(h.state, "idle")
        rows = h.sessions()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["outcome"], "completed")
        self.assertAlmostEqual(float(rows[0]["focus_actual_s"]), 10.0, delta=0.3)
        self.assertEqual(rows[0]["mode"], "sim")
        self.assertAlmostEqual(float(rows[0]["grace_used_s"]), 5.0, delta=0.3)

    def test_early_removal_during_focus(self):
        h = self.h
        h.act("phone_on")
        h.run(5.2 + 3.1 + 4.0)  # grace, travel, 4 s of focus
        self.assertEqual(h.state, "focus")
        h.act("phone_off")
        self.assertEqual(h.state, "interrupted")
        self.assertEqual(h.robot.beeps[-1], "sad")
        rows = h.sessions()
        self.assertEqual(rows[-1]["outcome"], "interrupted")
        self.assertAlmostEqual(float(rows[-1]["focus_actual_s"]), 4.0, delta=0.3)
        # default policy "stay": robot does not move afterwards
        h.run(5)
        self.assertEqual(h.robot.motion, "far")
        # putting the phone back starts a new session
        h.act("phone_on")
        self.assertEqual(h.state, "grace")

    def test_early_removal_while_driving_stops_robot(self):
        h = self.h
        h.act("phone_on")
        h.run(5.2 + 1.0)  # robot is half way
        self.assertEqual(h.robot.motion, "moving_away")
        h.act("phone_off")
        self.assertEqual(h.robot.motion, "stopped")  # stopped by the robot itself
        self.assertEqual(h.state, "interrupted")
        self.assertEqual(h.robot.beeps[-1], "sad")
        h.run(5)
        self.assertEqual(h.robot.motion, "stopped")

    def test_guard_stop_while_driving_is_handled_at_once(self):
        h = self.h
        h.act("phone_on")
        h.run(5.2 + 1.0)
        self.assertEqual(h.state, "departing")
        h.robot._set_motion("stopped", "obstacle")  # what the board sends on a ToF stop
        h.run(0.2)
        self.assertEqual(h.state, "stopped")
        self.assertIn("Obstacle", h.app.ctrl.note)
        self.assertEqual(h.sessions()[-1]["outcome"], "failed")
        self.assertIn("obstacle", h.sessions()[-1]["note"])

    def test_early_removal_in_grace(self):
        h = self.h
        h.act("phone_on")
        h.run(2)
        h.act("phone_off")
        self.assertEqual(h.state, "interrupted")
        self.assertEqual(h.robot.beeps, ["sad"])
        self.assertEqual(h.sessions()[-1]["outcome"], "cancelled_in_grace")
        self.assertEqual(h.robot.motion, "home")

    def test_stop_button(self):
        h = self.h
        h.act("phone_on")
        h.run(5.2 + 1.0)
        self.assertEqual(h.robot.motion, "moving_away")
        h.act("stop")
        self.assertEqual(h.state, "stopped")
        self.assertEqual(h.robot.motion, "stopped")
        h.run(10)  # nothing happens while stopped
        self.assertEqual(h.state, "stopped")
        self.assertEqual(h.robot.motion, "stopped")
        self.assertEqual(h.sessions()[-1]["outcome"], "stopped")
        h.act("recall")
        h.run(3.1)
        self.assertEqual(h.robot.motion, "home")
        h.act("reset")  # phone still on -> fresh session
        self.assertEqual(h.state, "grace")

    def test_stop_during_focus(self):
        h = self.h
        h.act("phone_on")
        h.run(5.2 + 3.1 + 2.0)
        h.act("stop")
        self.assertEqual(h.state, "stopped")
        self.assertAlmostEqual(float(h.sessions()[-1]["focus_actual_s"]), 2.0, delta=0.3)


class PolicyTest(unittest.TestCase):
    def test_return_home_after_early_removal(self):
        h = Harness(early_removal={"after": "return_home", "return_delay_s": 2})
        try:
            h.act("phone_on")
            h.run(5.2 + 3.1 + 1.0)
            h.act("phone_off")
            h.run(1.5)
            self.assertEqual(h.robot.motion, "far")
            h.run(1.0)
            self.assertEqual(h.robot.motion, "returning")
            h.run(3.1)
            self.assertEqual(h.robot.motion, "home")
        finally:
            h.close()

    def test_logs_are_separate_and_timestamped(self):
        h = Harness()
        try:
            h.act("phone_on")
            h.run(2)
            paths = h.app.log.paths()
            self.assertIn("/sim/", paths["events"].replace("\\", "/"))
            with open(paths["sensors"], newline="", encoding="utf-8") as f:
                rows = list(csv.DictReader(f))
            self.assertGreaterEqual(len(rows), 1)
            self.assertEqual(rows[0]["type"], "hb")
            self.assertTrue(rows[0]["host_iso"])
            self.assertTrue(rows[0]["device_t_ms"])
        finally:
            h.close()


if __name__ == "__main__":
    unittest.main()
