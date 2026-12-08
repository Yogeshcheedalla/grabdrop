"""Command line entry point.

  python -m grabdrop receive [--dir received] [--port 8765] [--name NAME]
  python -m grabdrop send FILE [--to NAME] [--camera 0] [--show]
  python -m grabdrop demo FILE          # sender with a simulated gesture script
  python -m grabdrop selftest           # offline checks, no camera needed
"""

from __future__ import annotations

import argparse
import sys
import time


def _cmd_receive(args) -> None:
    from .discovery import Advertiser
    from .server import ReceiveServer

    def on_receive(path, size):
        print(f"[grabdrop] received {size} bytes -> {path}")

    server = ReceiveServer(directory=args.dir, port=args.port, name=args.name,
                           on_receive=on_receive)
    server.start()
    print(f"[grabdrop] receiver '{server.name}' listening on port {server.port}")
    print(f"[grabdrop] saving files to {server.directory}")
    try:
        with Advertiser(server.name, server.port):
            print("[grabdrop] advertising on the local network (mDNS). Ctrl+C to stop.")
            while True:
                time.sleep(1)
    except KeyboardInterrupt:
        print("\n[grabdrop] stopping")
    finally:
        server.stop()


def _cmd_send(args) -> None:
    from .sender import run_sender

    run_sender(args.file, receiver_name=args.to, camera_index=args.camera,
               show=args.show)


def _cmd_demo(args) -> None:
    """End-to-end demo without a camera: starts a local receiver, then runs
    the sender state machine with a scripted fist/open sequence."""
    import os
    import threading

    from .client import send_file
    from .discovery import Receiver
    from .gesture import FIST, OPEN, OTHER, GestureDebouncer
    from .server import ReceiveServer

    received = []
    server = ReceiveServer(directory=args.dir, port=0,
                           on_receive=lambda p, s: received.append((p, s)))
    server.start()
    receiver = Receiver(name="local-demo", host="127.0.0.1", port=server.port)
    print(f"[demo] local receiver on {receiver.base_url}")

    script = [OTHER, OTHER, FIST, FIST, FIST, FIST, OTHER, OPEN, OPEN, OPEN, OPEN]
    debounce = GestureDebouncer(hold_frames=3)
    state = "IDLE"
    for pose in script:
        stable = debounce.update(pose)
        if state == "IDLE" and stable == FIST:
            state = "GRABBED"
            print(f"[demo] GRABBED {os.path.basename(args.file)}")
        elif state == "GRABBED" and stable == OPEN:
            result = send_file(receiver.base_url, args.file)
            print(f"[demo] DROPPED -> sent {result['bytes']} bytes")
            state = "IDLE"
    server.stop()
    ok = bool(received)
    print("[demo] " + ("OK - file arrived at " + received[0][0] if ok else "FAILED"))
    sys.exit(0 if ok else 1)


def _cmd_selftest(_args) -> None:
    import os
    import tempfile

    from .gesture import FIST, OPEN, classify
    from .client import send_file, health
    from .server import ReceiveServer

    failures = []

    def check(label, cond):
        print(f"[selftest] {label}: {'ok' if cond else 'FAIL'}")
        if not cond:
            failures.append(label)

    wrist = (0.5, 0.5, 0.0)

    def make_hand(tip_dist, pip_dist):
        lms = [wrist] * 21
        for mcp, pip, tip in [(5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)]:
            lms[mcp] = (0.5, 0.5 - pip_dist * 0.7, 0.0)
            lms[pip] = (0.5, 0.5 - pip_dist, 0.0)
            lms[tip] = (0.5, 0.5 - tip_dist, 0.0)
        return lms

    check("classify fist", classify(make_hand(0.06, 0.12)) == FIST)
    check("classify open", classify(make_hand(0.22, 0.12)) == OPEN)

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, "hello.txt")
        with open(src, "wb") as fh:
            fh.write(b"grabdrop selftest " * 1000)
        dst = os.path.join(tmp, "received")
        got = []
        server = ReceiveServer(directory=dst, port=0,
                               on_receive=lambda p, s: got.append((p, s)))
        server.start()
        url = f"http://127.0.0.1:{server.port}"
        check("server health", health(url))
        result = send_file(url, src)
        with open(result["saved"], "rb") as fh:
            check("transfer bytes match", fh.read() == b"grabdrop selftest " * 1000)
        server.stop()

    try:
        import cv2, mediapipe, zeroconf, requests  # noqa: F401
        check("dependencies import", True)
    except Exception as exc:
        print(f"[selftest] dependencies import: FAIL ({exc})")
        failures.append("dependencies")

    try:
        import numpy as np
        from .hands import ensure_model
        import mediapipe as mp
        from mediapipe.tasks.python.vision import (
            HandLandmarker, HandLandmarkerOptions, RunningMode)
        from mediapipe.tasks.python import BaseOptions

        model = ensure_model()
        opts = HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model),
            running_mode=RunningMode.VIDEO, num_hands=1)
        landmarker = HandLandmarker.create_from_options(opts)
        blank = np.zeros((480, 640, 3), dtype=np.uint8)
        img = mp.Image(image_format=mp.ImageFormat.SRGB, data=blank)
        result = landmarker.detect_for_video(img, 1)
        landmarker.close()
        check("mediapipe pipeline runs", result.hand_landmarks == [])
    except Exception as exc:
        print(f"[selftest] mediapipe pipeline runs: FAIL ({exc})")
        failures.append("mediapipe pipeline")

    print("[selftest] " + ("all good" if not failures else f"failures: {failures}"))
    sys.exit(1 if failures else 0)


def main(argv=None) -> None:
    if argv is None and len(sys.argv) <= 1:
        from .gui import main as gui_main
        gui_main()
        return

    parser = argparse.ArgumentParser(prog="grabdrop",
                                     description="gesture-based LAN file transfer")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("receive", help="run the receiver on this laptop")
    p.add_argument("--dir", default="received", help="where to save files")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--name", default=None, help="service name (default: hostname)")
    p.set_defaults(func=_cmd_receive)

    p = sub.add_parser("send", help="run the gesture sender on this laptop")
    p.add_argument("file", help="file to grab and drop")
    p.add_argument("--to", default=None, help="receiver name (default: first found)")
    p.add_argument("--camera", type=int, default=0)
    p.add_argument("--show", action="store_true",
                   help="show an OpenCV preview window (needs a display)")
    p.set_defaults(func=_cmd_send)

    p = sub.add_parser("demo", help="no-camera end-to-end demo on this machine")
    p.add_argument("file")
    p.add_argument("--dir", default="received")
    p.set_defaults(func=_cmd_demo)

    p = sub.add_parser("selftest", help="offline checks (no camera)")
    p.set_defaults(func=_cmd_selftest)

    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
