"""Generate a demo video of grabdrop WITHOUT a camera.

What is real in the video: the gesture classifier, the debouncer, the
sender state machine, the receiver server, and the actual file transfer.
What is simulated: the webcam and the MediaPipe detector. The frames show
a synthetic hand skeleton whose 21 landmarks are fed through the real
classifier, so the poses that drive the demo are genuinely recognized by
grabdrop's own code. The video is labeled accordingly.

Usage:  python make_demo_video.py [out.mp4]
"""

import os
import sys
import time

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from grabdrop.client import send_file
from grabdrop.gesture import FIST, OPEN, GestureDebouncer, classify
from grabdrop.server import ReceiveServer

W, H = 1280, 480
CAM_W = 640
FPS = 10

# MediaPipe hand connections
BONES = [(0, 1), (1, 2), (2, 3), (3, 4),
         (0, 5), (5, 6), (6, 7), (7, 8),
         (5, 9), (9, 10), (10, 11), (11, 12),
         (9, 13), (13, 14), (14, 15), (15, 16),
         (13, 17), (17, 18), (18, 19), (19, 20),
         (0, 17)]

OPEN_HAND = {
    0: (0.50, 0.85),
    1: (0.42, 0.72), 2: (0.36, 0.62), 3: (0.32, 0.54), 4: (0.29, 0.47),
    5: (0.46, 0.62), 6: (0.45, 0.48), 7: (0.45, 0.38), 8: (0.45, 0.29),
    9: (0.52, 0.60), 10: (0.53, 0.44), 11: (0.53, 0.34), 12: (0.53, 0.25),
    13: (0.58, 0.62), 14: (0.60, 0.48), 15: (0.61, 0.38), 16: (0.62, 0.29),
    17: (0.64, 0.66), 18: (0.67, 0.55), 19: (0.68, 0.47), 20: (0.69, 0.40),
}
FIST_HAND = {
    0: (0.50, 0.85),
    1: (0.44, 0.72), 2: (0.40, 0.66), 3: (0.42, 0.60), 4: (0.47, 0.58),
    5: (0.46, 0.62), 6: (0.45, 0.55), 7: (0.46, 0.58), 8: (0.47, 0.62),
    9: (0.52, 0.60), 10: (0.53, 0.53), 11: (0.53, 0.56), 12: (0.53, 0.61),
    13: (0.58, 0.62), 14: (0.59, 0.56), 15: (0.59, 0.59), 16: (0.59, 0.63),
    17: (0.63, 0.66), 18: (0.65, 0.61), 19: (0.65, 0.63), 20: (0.64, 0.67),
}

# script: (start_frame, end_frame, from_pose, to_pose) - linear blend
SCRIPT = [
    (0, 25, None, None),        # title
    (25, 60, OPEN_HAND, OPEN_HAND),
    (60, 75, OPEN_HAND, FIST_HAND),   # close into fist
    (75, 110, FIST_HAND, FIST_HAND),  # hold fist -> GRABBED
    (110, 125, FIST_HAND, OPEN_HAND), # open -> DROP + real send
    (125, 175, OPEN_HAND, OPEN_HAND),
    (175, 200, None, None),     # end card
]


def blend(a, b, t):
    if a is None:
        return None
    return {k: (a[k][0] + (b[k][0] - a[k][0]) * t,
                a[k][1] + (b[k][1] - a[k][1]) * t) for k in a}


def draw_camera_panel(hand, pose_label, state):
    img = np.full((H, CAM_W, 3), (25, 25, 30), np.uint8)
    cv2.putText(img, "SIMULATED CAMERA INPUT", (10, 24),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 200, 255), 1)
    cv2.putText(img, "real classifier / real transfer, scripted hand",
                (10, 46), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (120, 120, 120), 1)
    if hand is not None:
        pts = {k: (int(x * CAM_W), int(y * H)) for k, (x, y) in hand.items()}
        for a, b in BONES:
            cv2.line(img, pts[a], pts[b], (60, 180, 60), 2)
        for k, p in pts.items():
            cv2.circle(img, p, 4, (255, 255, 255), -1)
        cv2.putText(img, f"pose: {pose_label}", (10, H - 40),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
        cv2.putText(img, f"state: {state}", (10, H - 12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 200, 0), 2)
    return img


def draw_terminal_panel(lines):
    img = np.full((H, W - CAM_W, 3), (12, 12, 12), np.uint8)
    cv2.putText(img, "grabdrop terminal (sender + receiver)", (10, 24),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (150, 150, 150), 1)
    y = 55
    for line in lines[-14:]:
        cv2.putText(img, line[:72], (10, y), cv2.FONT_HERSHEY_SIMPLEX,
                    0.5, (0, 230, 0), 1)
        y += 30
    return img


def title_card(text, sub):
    img = np.full((H, W, 3), (15, 15, 20), np.uint8)
    size = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.4, 3)[0]
    cv2.putText(img, text, ((W - size[0]) // 2, H // 2 - 20),
                cv2.FONT_HERSHEY_SIMPLEX, 1.4, (255, 255, 255), 3)
    s2 = cv2.getTextSize(sub, cv2.FONT_HERSHEY_SIMPLEX, 0.7, 1)[0]
    cv2.putText(img, sub, ((W - s2[0]) // 2, H // 2 + 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 1)
    return img


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "grabdrop-demo.mp4"
    workdir = os.path.dirname(os.path.abspath(__file__))
    payload = os.path.join(workdir, "demo-payload.txt")
    with open(payload, "w") as fh:
        fh.write("hello from grabdrop!\n" * 4000)  # ~80 KB real file
    rx_dir = os.path.join(workdir, "received")

    received = []
    server = ReceiveServer(directory=rx_dir, port=0, name="demo-laptop",
                           on_receive=lambda p, s: received.append((p, s)))
    server.start()
    port = server.port

    log = [f"$ python -m grabdrop receive   # other laptop",
           f"[grabdrop] receiver 'demo-laptop' listening on port {port}",
           f"$ python -m grabdrop send demo-payload.txt",
           f"[grabdrop] target: demo-laptop at http://192.168.1.20:{port}",
           "[grabdrop] ready. FIST = grab, OPEN hand = drop."]

    debounce = GestureDebouncer(hold_frames=3)
    state = "IDLE"
    writer = cv2.VideoWriter(out, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    if not writer.isOpened():
        raise SystemExit("VideoWriter failed to open (codec mp4v unavailable)")

    total = SCRIPT[-1][1]
    sent = False
    for frame_i in range(total):
        hand, pose_label = None, "-"
        for start, end, a, b in SCRIPT:
            if start <= frame_i < end:
                if a is None:
                    card = (title_card("grabdrop",
                                       "fist to grab - open hand to drop")
                            if frame_i < 50 else
                            title_card("file delivered",
                                       "original code - MediaPipe + mDNS + HTTP"))
                    writer.write(card)
                    hand = "__card__"
                    break
                t = (frame_i - start) / max(1, end - start)
                hand = blend(a, b, t)
                lms = [(x, y, 0.0) for k, (x, y) in sorted(hand.items())]
                lms = [lms[i] for i in range(21)]
                # index 0..20 must match landmark order
                pose = classify(lms)
                stable = debounce.update(pose)
                pose_label = stable

                if state == "IDLE" and stable == FIST:
                    state = "GRABBED"
                    log.append("[grabdrop] GRABBED demo-payload.txt - open hand to drop")
                elif state == "GRABBED" and stable == OPEN and not sent:
                    state = "SENDING"
                    log.append("[grabdrop] DROP - sending to demo-laptop ...")
                    result = send_file(f"http://127.0.0.1:{port}", payload)
                    sent = True
                    state = "SENT"
                    log.append(f"[grabdrop] SENT {result['bytes']} bytes (real HTTP transfer)")
                    log.append(f"[receiver] saved -> received/{os.path.basename(result['saved'])}")
                    state = "IDLE"
                frame = np.hstack([draw_camera_panel(hand, pose_label, state),
                                   draw_terminal_panel(log)])
                writer.write(frame)
                break
    writer.release()
    server.stop()
    ok = bool(received)
    print(f"video written: {out} ({os.path.getsize(out)} bytes)")
    print(f"transfer inside video: {'real and completed' if ok else 'FAILED'}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
