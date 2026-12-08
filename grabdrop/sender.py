"""Sender app: fist = grab the file, open hand = drop (send) it.

State machine:
    IDLE --fist--> GRABBED --open--> sending --> SENT --cooldown--> IDLE
Escape hatch: press Ctrl+C (or q in the optional preview window).
"""

from __future__ import annotations

import os
import time
from typing import Optional

from .client import send_file
from .discovery import Receiver, browse, pick
from .gesture import FIST, OPEN, GestureDebouncer
from .hands import GestureCamera

SEND_COOLDOWN_S = 3.0


def run_sender(file_path: str, receiver: Optional[Receiver] = None,
               receiver_name: Optional[str] = None, camera_index: int = 0,
               show: bool = False, browse_timeout: float = 3.0) -> None:
    if not os.path.isfile(file_path):
        raise SystemExit(f"no such file: {file_path}")

    if receiver is None:
        print(f"[grabdrop] looking for receivers on the network ({browse_timeout:.0f}s)...")
        found = browse(browse_timeout)
        if not found:
            raise SystemExit(
                "no receivers found. Start one with `python -m grabdrop receive` "
                "on the other laptop, on the same Wi-Fi."
            )
        print("[grabdrop] found: " + ", ".join(f"{r.name} ({r.base_url})" for r in found))
        receiver = pick(found, receiver_name)
        if receiver is None:
            raise SystemExit(f"no receiver named {receiver_name!r} among: "
                             + ", ".join(r.name for r in found))
    print(f"[grabdrop] target: {receiver.name} at {receiver.base_url}")

    cam = GestureCamera(camera_index=camera_index)
    debounce = GestureDebouncer(hold_frames=3)
    state = "IDLE"
    cooldown_until = 0.0
    print(f"[grabdrop] ready. File: {os.path.basename(file_path)}")
    print("[grabdrop] make a FIST to grab, then an OPEN hand to drop (send). Ctrl+C to quit.")

    try:
        while True:
            pose, _lm, frame = cam.read()
            stable = debounce.update(pose if pose != "none" else "other")
            now = time.time()

            if state == "IDLE" and stable == FIST and now >= cooldown_until:
                state = "GRABBED"
                print(f"[grabdrop] GRABBED {os.path.basename(file_path)} - open hand to drop")
            elif state == "GRABBED" and stable == OPEN:
                print(f"[grabdrop] DROP - sending to {receiver.name} ...")
                try:
                    result = send_file(receiver.base_url, file_path)
                    print(f"[grabdrop] SENT {result['bytes']} bytes -> {result['saved']}")
                except Exception as exc:  # network errors should not kill the app
                    print(f"[grabdrop] send failed: {exc}")
                state = "IDLE"
                cooldown_until = time.time() + SEND_COOLDOWN_S

            if show:
                cv2 = cam.cv2
                cv2.putText(frame, f"state={state} pose={stable}", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
                cv2.imshow("grabdrop", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    except KeyboardInterrupt:
        print("\n[grabdrop] bye")
    finally:
        cam.release()
        if show:
            cam.cv2.destroyAllWindows()
