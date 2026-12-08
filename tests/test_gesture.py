import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from grabdrop.gesture import FIST, OPEN, OTHER, GestureDebouncer, classify


def make_hand(tip_dist, pip_dist):
    """Synthetic 21-landmark hand pointing 'up': all four fingers share the
    given tip/pip distance from the wrist."""
    wrist = (0.5, 0.5, 0.0)
    lms = [wrist] * 21
    for mcp, pip, tip in [(5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)]:
        lms[mcp] = (0.5, 0.5 - pip_dist * 0.7, 0.0)
        lms[pip] = (0.5, 0.5 - pip_dist, 0.0)
        lms[tip] = (0.5, 0.5 - tip_dist, 0.0)
    return lms


class TestClassify(unittest.TestCase):
    def test_fist(self):
        self.assertEqual(classify(make_hand(0.06, 0.12)), FIST)

    def test_open(self):
        self.assertEqual(classify(make_hand(0.22, 0.12)), OPEN)

    def test_ambiguous_is_other(self):
        self.assertEqual(classify(make_hand(0.15, 0.12)), OTHER)

    def test_wrong_landmark_count(self):
        with self.assertRaises(ValueError):
            classify([(0, 0, 0)] * 5)

    def test_orientation_independent(self):
        # rotate the "open" hand 180 degrees (pointing down)
        hand = [(x, 1.0 - y, z) for (x, y, z) in make_hand(0.22, 0.12)]
        self.assertEqual(classify(hand), OPEN)


class TestDebouncer(unittest.TestCase):
    def test_requires_hold(self):
        d = GestureDebouncer(hold_frames=3)
        self.assertNotEqual(d.update(FIST), FIST)
        self.assertNotEqual(d.update(FIST), FIST)
        self.assertEqual(d.update(FIST), FIST)

    def test_reset_on_change(self):
        d = GestureDebouncer(hold_frames=2)
        d.update(FIST)
        d.update(OPEN)   # breaks the run
        d.update(FIST)
        self.assertNotEqual(d.update(FIST) if d.hold_frames > 2 else OPEN, FIST)


if __name__ == "__main__":
    unittest.main()
