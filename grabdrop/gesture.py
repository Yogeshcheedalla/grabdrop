"""Pure hand-pose classification from 21 hand landmarks.

No camera or MediaPipe dependency here: this module takes a list of 21
(x, y, z) points in MediaPipe hand-landmark order and classifies the pose
as "fist", "open", or "other". Keeping it pure makes it unit-testable.

Landmark indices (MediaPipe hand model):
    0 wrist
    1-4   thumb  (cmc, mcp, ip, tip)
    5-8   index  (mcp, pip, dip, tip)
    9-12  middle (mcp, pip, dip, tip)
    13-16 ring   (mcp, pip, dip, tip)
    17-20 pinky  (mcp, pip, dip, tip)
"""

from __future__ import annotations

import math
from typing import List, Sequence, Tuple

Landmark = Tuple[float, float, float]

WRIST = 0
# (mcp, pip, tip) for index, middle, ring, pinky
FINGERS = [(5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)]
THUMB = (2, 3, 4)

FIST = "fist"
OPEN = "open"
OTHER = "other"


def _dist(a: Landmark, b: Landmark) -> float:
    return math.dist(a, b)


def finger_extension(landmarks: Sequence[Landmark], mcp: int, pip: int, tip: int) -> float:
    """Ratio of tip-to-wrist distance over pip-to-wrist distance.

    > 1 means the fingertip is further from the wrist than the middle
    joint, i.e. the finger is extended. Orientation independent.
    """
    wrist = landmarks[WRIST]
    d_tip = _dist(landmarks[tip], wrist)
    d_pip = _dist(landmarks[pip], wrist)
    if d_pip == 0:
        return 0.0
    return d_tip / d_pip


def classify(landmarks: Sequence[Landmark],
             folded_max: float = 1.15,
             extended_min: float = 1.35) -> str:
    """Classify a 21-landmark hand pose.

    folded_max:    a finger counts as folded when tip/pip wrist-distance
                   ratio is below this.
    extended_min:  a finger counts as extended above this.
    Returns FIST, OPEN, or OTHER.
    """
    if len(landmarks) != 21:
        raise ValueError(f"expected 21 landmarks, got {len(landmarks)}")

    ratios = [finger_extension(landmarks, mcp, pip, tip) for mcp, pip, tip in FINGERS]
    folded = sum(1 for r in ratios if r < folded_max)
    extended = sum(1 for r in ratios if r > extended_min)

    if folded == 4:
        return FIST
    if extended == 4:
        return OPEN
    return OTHER


class GestureDebouncer:
    """Requires a pose to hold for `hold_frames` consecutive frames before
    it is reported, so single-frame misreads do not trigger actions."""

    def __init__(self, hold_frames: int = 3):
        self.hold_frames = hold_frames
        self._candidate = OTHER
        self._count = 0
        self._stable = OTHER

    def update(self, pose: str) -> str:
        if pose == self._stable:
            self._candidate = pose
            self._count = 0
            return self._stable
        if pose == self._candidate:
            self._count += 1
        else:
            self._candidate = pose
            self._count = 1
        if self._count >= self.hold_frames:
            self._stable = pose
            self._count = 0
        return self._stable
