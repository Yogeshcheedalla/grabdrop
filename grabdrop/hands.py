"""Webcam + MediaPipe hand tracking, using the MediaPipe Tasks API.

Yields (pose, landmarks) per frame. The heavy lifting (HandLandmarker)
lives here so the rest of the app stays camera-free and testable.
"""

from __future__ import annotations

import os
import sys
import urllib.request
from typing import List, Optional, Tuple

from .gesture import Landmark, classify

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/"
    "hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
)


def default_model_path() -> str:
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(
        os.path.dirname(os.path.abspath(__file__))
    )
    return os.path.join(base, "models", "hand_landmarker.task")


def ensure_model(path: Optional[str] = None) -> str:
    """Return a path to the hand_landmarker.task model, downloading it if
    missing. The model is Google's MediaPipe model (~8 MB), not bundled in
    the zip because of its size; see README for its license/source."""
    path = path or default_model_path()
    if os.path.exists(path) and os.path.getsize(path) > 1_000_000:
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print(f"[grabdrop] downloading hand model to {path} ...")
    urllib.request.urlretrieve(MODEL_URL, path)
    return path


class GestureCamera:
    """Reads webcam frames and classifies the visible hand pose."""

    def __init__(self, camera_index: int = 0, model_path: Optional[str] = None):
        import cv2  # deferred so non-camera code imports without OpenCV
        import mediapipe as mp

        self.cv2 = cv2
        self.mp = mp
        model = ensure_model(model_path)

        from mediapipe.tasks.python.vision import (
            HandLandmarker,
            HandLandmarkerOptions,
            RunningMode,
        )
        from mediapipe.tasks.python import BaseOptions

        options = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model),
            running_mode=RunningMode.VIDEO,
            num_hands=1,
            min_hand_detection_confidence=0.5,
            min_hand_presence_confidence=0.5,
            min_tracking_confidence=0.5,
        )
        self.landmarker = HandLandmarker.create_from_options(options)
        if sys.platform == "win32":
            self.cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
            if not self.cap.isOpened():
                self.cap = cv2.VideoCapture(camera_index)
        else:
            self.cap = cv2.VideoCapture(camera_index)
        if not self.cap.isOpened():
            raise RuntimeError(
                f"could not open camera {camera_index} - check OS camera "
                "permissions and that no other app is using it"
            )
        self._ts_ms = 0

    def read(self) -> Tuple[str, Optional[List[Landmark]], object]:
        """Read one frame. Returns (pose, landmarks_or_None, bgr_frame)."""
        import time

        ok, frame = False, None
        for _ in range(10):
            ok, frame = self.cap.read()
            if ok and frame is not None:
                break
            time.sleep(0.05)
        if not ok or frame is None:
            raise RuntimeError("camera frame read failed")
        self._ts_ms += 33  # monotonic timestamps; ~30 fps assumption is fine
        rgb = self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2RGB)
        mp_image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        result = self.landmarker.detect_for_video(mp_image, self._ts_ms)
        if not result.hand_landmarks:
            return "none", None, frame
        lm = [(p.x, p.y, p.z) for p in result.hand_landmarks[0]]
        return classify(lm), lm, frame

    def release(self) -> None:
        self.cap.release()
        self.landmarker.close()
