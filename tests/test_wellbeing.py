"""Sitting and water reminders: pure rules with a fake clock, plus one run
through the App so the note, beep and face-page field are checked end to end."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fmm import config  # noqa: E402
from fmm.wellbeing import Wellbeing  # noqa: E402
from tests.test_flow import Harness  # noqa: E402

CFG = {"sit_limit_s": 600, "repeat_s": 120, "break_idle_s": 60, "water_every_s": 900}


def feed(w, start, end, idle=1.0, state="idle", dt=10):
    got = []
    t = start
    while t < end:
        t += dt
        got += [(t, r) for r in w.update(t, idle, state)]
    return got


class WellbeingRules(unittest.TestCase):
    def test_stand_after_sit_limit_then_repeat(self):
        w = Wellbeing(CFG)
        got = feed(w, 0, 860)
        stands = [t for t, r in got if r == "stand"]
        self.assertEqual(stands[0], 610)          # first sample past 600 s of sitting
        self.assertEqual(stands[1], 730)          # then every repeat_s
        self.assertEqual(len(stands), 3)

    def test_break_resets_sitting(self):
        w = Wellbeing(CFG)
        feed(w, 0, 500)
        w.update(510, 90, "idle")                 # 90 s without input = stood up
        self.assertEqual(w.breaks, 1)
        got = feed(w, 510, 1200)
        stands = [t for t, r in got if r == "stand"]
        self.assertEqual(stands, [1120])          # timer restarted at 519 s

    def test_water_every_n_minutes_of_sitting(self):
        w = Wellbeing(dict(CFG, sit_limit_s=10_000))
        got = feed(w, 0, 1900)
        waters = [t for t, r in got if r == "water"]
        self.assertEqual(len(waters), 2)

    def test_no_reminder_during_focus_given_after(self):
        w = Wellbeing(CFG)
        got = feed(w, 0, 900, state="focus")
        self.assertEqual(got, [])
        out = w.update(910, 1.0, "done")
        self.assertIn("stand", out)

    def test_unknown_idle_is_ignored(self):
        w = Wellbeing(CFG)
        self.assertEqual(w.update(10, None, "idle"), [])
        self.assertIsNone(w.sit_start)


class WellbeingInApp(unittest.TestCase):
    def test_reminder_reaches_page_and_robot(self):
        h = Harness()
        limit = h.app.well_cfg["sit_limit_s"]
        for _ in range(int(limit / 2) + 2):
            h.clock.t += 2
            h.app.enqueue_idle(1.0)
            h.app.step()
        snap = h.app.snapshot()
        self.assertEqual(snap["reminder"], "stand")
        self.assertGreaterEqual(snap["reminders"], 1)
        self.assertIn("stand up", snap["note"])
        self.assertGreater(snap["sitting_s"], limit - 5)
        h.act("ok")
        self.assertIsNone(h.app.snapshot()["reminder"])

    def test_defaults_are_sane(self):
        w = config.load(None)["wellbeing"]
        self.assertLess(w["break_idle_s"], w["sit_limit_s"])
        self.assertLessEqual(w["repeat_s"], w["sit_limit_s"])


if __name__ == "__main__":
    unittest.main()
