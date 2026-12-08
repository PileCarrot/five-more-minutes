"""Parser tests for the Mac collectors (macOS command output samples)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fmm.collect import parse_front_app, parse_idle, parse_power  # noqa: E402
from fmm.pmset_history import parse  # noqa: E402

PMSET = """\
Time stamp                Domain                	Message                                                                         	Duration  	Delay
2026-12-01 08:59:58 +0000 Sleep               	Entering Sleep state due to 'Idle Sleep':TCPKeepAlive=active Using Batt (Charge:81%)	1200 secs
2026-12-01 09:20:01 +0000 Wake                	Wake from Deep Idle [CDNVA] : due to UserActivity Assertion Using AC (Charge:80%)	133 secs
2026-12-01 09:20:02 +0000 Notification        	Display is turned on
2026-12-01 23:10:44 +0000 Notification        	Display is turned off
2026-12-02 02:00:00 +0000 DarkWake            	DarkWake from Deep Idle [CDN] : due to RTC/Maintenance Using Batt (Charge:79%)	45 secs
2026-12-02 02:00:00 +0000 Assertions          	PID 123(powerd) Created InternalPreventSleep
"""


class CollectParsers(unittest.TestCase):
    def test_idle(self):
        out = '    |   "HIDIdleTime" = 12345678901\n'
        self.assertEqual(parse_idle(out), 12.3)
        self.assertIsNone(parse_idle(""))

    def test_front_app(self):
        self.assertEqual(parse_front_app('"LSDisplayName"="Visual Studio Code"\n'), "Visual Studio Code")
        self.assertEqual(parse_front_app('"name"="Safari"'), "Safari")
        self.assertEqual(parse_front_app(""), "")

    def test_power(self):
        ac = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t85%; charging; 0:40 remaining"
        self.assertEqual(parse_power(ac), ("AC", 85))
        bat = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t52%; discharging;"
        self.assertEqual(parse_power(bat), ("battery", 52))


class PmsetParser(unittest.TestCase):
    def test_events(self):
        rows = parse(PMSET)
        self.assertEqual([r["event"] for r in rows],
                         ["sleep", "wake", "display_on", "display_off", "darkwake"])
        self.assertEqual(rows[0]["time_iso"], "2026-12-01T08:59:58+00:00")
        self.assertIsInstance(rows[0]["unix"], int)


if __name__ == "__main__":
    unittest.main()


class SegbParser(unittest.TestCase):
    def test_records_and_sessions(self):
        import struct
        from fmm.screentime_parse import COCOA, parse_segb, transitions_to_sessions

        def rec(started, unix, bundle):
            b = bundle.encode()
            return (b"\x7a\xd1\x03\x75\x0a\x00\x00\x00\x10\x01\x18" + bytes([started]) + b"\x21"
                    + struct.pack("<d", unix - COCOA) + b"\x32" + bytes([len(b)]) + b + b"\x4a\x021.\x00\x00")
        t = 1796700000
        data = b"SEGB" + b"\x00" * 28 + rec(1, t, "com.openai.chat") + rec(0, t + 60, "com.openai.chat") \
            + rec(1, t + 60, "com.tencent.xin") + rec(0, t + 200, "com.tencent.xin")
        ev = parse_segb(data)
        self.assertEqual(len(ev), 4)
        self.assertEqual(ev[0], (float(t), True, "com.openai.chat"))
        s = transitions_to_sessions(ev)
        self.assertEqual([(b, round(t1 - t0)) for b, t0, t1 in s], [("com.openai.chat", 60), ("com.tencent.xin", 140)])


class SingleForeground(unittest.TestCase):
    def test_lock_screen_ends_open_app(self):
        from fmm.screentime_parse import transitions_to_sessions
        ev = [(0.0, True, "com.netease.cloudmusic"), (60.0, True, "com.apple.SleepLockScreen"),
              (7200.0, False, "com.netease.cloudmusic")]
        s = transitions_to_sessions(ev)
        self.assertEqual([(b, t1 - t0) for b, t0, t1 in s], [("com.netease.cloudmusic", 60.0)])


class BrowserSplit(unittest.TestCase):
    def test_categories_and_credit(self):
        from fmm.browser_split import credit, web_category
        self.assertEqual(web_category("canvas.imperial.ac.uk"), "study_work")
        self.assertEqual(web_category("xiaohongshu.com"), "social_media")
        self.assertEqual(web_category("search.bilibili.com"), "video_entertainment")
        self.assertEqual(web_category("example.org"), "unclassified")
        nav_t, nav_c = [0.0, 100.0], ["study_work", "social_media"]
        sec = credit([(50.0, 160.0)], nav_t, nav_c)
        self.assertAlmostEqual(sec[(0, "study_work")], 50.0)
        self.assertAlmostEqual(sec[(0, "social_media")], 60.0)
