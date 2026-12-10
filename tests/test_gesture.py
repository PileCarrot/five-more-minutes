"""Gesture classifier and debouncer, on synthetic MediaPipe-style landmarks
(no camera, no mediapipe needed)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fmm.gesture import Debouncer, classify  # noqa: E402

# Upright right hand facing the camera, image coordinates (y grows downwards).
WRIST = (100, 300)
MCP_X = {"index": 70, "middle": 95, "ring": 120, "pinky": 145}


def hand(index, middle, ring, pinky, thumb, thumb_up=False):
    pts = [None] * 21
    pts[0] = WRIST
    for base, name, ext in ((5, "index", index), (9, "middle", middle),
                            (13, "ring", ring), (17, "pinky", pinky)):
        x = MCP_X[name]
        pts[base] = (x, 200)
        if ext:   # straight up
            pts[base + 1], pts[base + 2], pts[base + 3] = (x, 160), (x, 130), (x, 100)
        else:     # curled back towards the palm
            pts[base + 1], pts[base + 2], pts[base + 3] = (x, 175), (x + 3, 195), (x + 3, 215)
    pts[1], pts[2], pts[3] = (80, 275), (60, 250), (48, 230)
    if thumb_up:
        pts[4] = (45, 90)        # thumb pointing up, above everything else
    elif thumb:
        pts[4] = (25, 205)       # thumb out to the side
    else:
        pts[4] = (78, 215)       # thumb folded across the palm
    return pts


class Classify(unittest.TestCase):
    def test_open_palm(self):
        self.assertEqual(classify(hand(1, 1, 1, 1, thumb=True)), "open_palm")

    def test_v_sign(self):
        self.assertEqual(classify(hand(1, 1, 0, 0, thumb=False)), "v_sign")

    def test_thumbs_up(self):
        self.assertEqual(classify(hand(0, 0, 0, 0, thumb=True, thumb_up=True)), "thumbs_up")

    def test_fist_and_pointing_are_ignored(self):
        self.assertIsNone(classify(hand(0, 0, 0, 0, thumb=False)))
        self.assertIsNone(classify(hand(1, 0, 0, 0, thumb=False)))

    def test_bad_input(self):
        self.assertIsNone(classify([]))


class Debounce(unittest.TestCase):
    def test_fires_once_after_hold_then_cools_down(self):
        d = Debouncer(hold=0.8, cooldown=3.0)
        self.assertIsNone(d.update("open_palm", 0.0))
        self.assertIsNone(d.update("open_palm", 0.5))
        self.assertEqual(d.update("open_palm", 0.85), ("open_palm", 0.0))
        self.assertIsNone(d.update("open_palm", 1.5))   # cooling down
        self.assertIsNone(d.update("open_palm", 3.8))   # cooldown ends at 0.85 + 3.0
        self.assertIsNone(d.update("open_palm", 4.0))   # new hold starts
        self.assertEqual(d.update("open_palm", 4.9), ("open_palm", 4.0))

    def test_changing_gesture_restarts_the_hold(self):
        d = Debouncer(hold=0.8)
        d.update("open_palm", 0.0)
        d.update("v_sign", 0.6)
        self.assertIsNone(d.update("v_sign", 1.0))
        self.assertEqual(d.update("v_sign", 1.45), ("v_sign", 0.6))

    def test_one_dropped_frame_is_tolerated(self):
        d = Debouncer(hold=0.8, grace=0.25)
        d.update("v_sign", 0.0)
        d.update(None, 0.1)
        self.assertEqual(d.update("v_sign", 0.85), ("v_sign", 0.0))


if __name__ == "__main__":
    unittest.main()
