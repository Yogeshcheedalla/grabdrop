# grabdrop

Gesture-based file transfer between two laptops on the same Wi-Fi.
Make a **fist** over the sender's webcam to grab the selected file, then an
**open hand** to drop it - the file flies to the other laptop.

Inspired by the idea behind Huawei's gesture transfer feature, built from
scratch with open-source parts. No Huawei code, assets, or compatibility -
this is an original, independent implementation.

## How it works

1. **Gesture**: MediaPipe's HandLandmarker tracks 21 hand points from the
   webcam. A pure-geometry classifier (`grabdrop/gesture.py`) compares each
   fingertip's distance from the wrist against its middle joint: all four
   fingers folded = fist, all four extended = open. A debouncer requires the
   pose to hold for 3 frames so twitches don't trigger transfers.
2. **Discovery**: the receiver advertises itself with Zeroconf (mDNS) as
   `_grabdrop._tcp.local.`; the sender browses the LAN and picks one.
3. **Transfer**: plain HTTP POST of the raw file bytes to the receiver,
   which saves it in its `received/` folder.

## Setup (both laptops)

Needs Python 3.9-3.12 and a webcam on the sending laptop.

```bash
pip install -r requirements.txt
```

The MediaPipe hand model (~8 MB) is downloaded automatically on first run
to `models/hand_landmarker.task`. If you already have the zip with the
model included, it is used directly.

## Run it

On the receiving laptop:

```bash
python -m grabdrop receive
```

On the sending laptop:

```bash
python -m grabdrop send path/to/file.zip
```

Then: **fist** to grab, **open hand** to drop. The terminal shows
`GRABBED` / `DROP` / `SENT` as it happens. Ctrl+C quits.

Useful flags:

- `python -m grabdrop send file.zip --to <receiver-name>` pick a specific receiver
- `python -m grabdrop send file.zip --show` OpenCV preview window (needs a display)
- `python -m grabdrop receive --dir ~/DropZone --port 8765 --name kitchen-laptop`

## Demo video

`grabdrop-demo.mp4` shows the full flow (grab with a fist, drop with an
open hand, file arrives). The hand on screen is a **simulated camera
feed**: the webcam and MediaPipe detector are replaced by scripted
landmarks, but those landmarks go through grabdrop's real classifier,
debouncer, state machine and a real HTTP transfer to a real receiver.
Regenerate it with:

```bash
python make_demo_video.py            # writes grabdrop-demo.mp4
```

## Try it without a camera

```bash
python -m grabdrop selftest     # offline checks: classifier, transfer, MediaPipe pipeline
python -m grabdrop demo file.zip  # scripted fist/open against a local receiver
python -m unittest discover -s tests -v   # unit tests
```

## Honest limits

- Both laptops must be on the **same Wi-Fi**, and the network must allow
  mDNS multicast. Many office/campus networks block it; a phone hotspot
  with both laptops attached usually works.
- The transfer is **plain HTTP** on the local network - fine for a demo on
  a network you trust, not encrypted, no authentication.
- Gesture recognition needs **decent lighting** and one visible hand.
  Fist vs. open is robust; subtle poses are not the goal here.
- The demo flow grabs and drops from the **same camera** (fist = arm the
  file, open = send). True cross-device "grab here, drop there" would need
  the two laptops to coordinate gesture state over the network - a natural
  next step, sketched below.
- Only one file at a time; no folders (zip the folder first).

## Next steps if you want to extend it

- Cross-device drop: receiver also runs a camera; it accepts a transfer
  only while an open hand is visible on its side (the server already has a
  hook point in `server.py` where you could gate `do_POST` on a shared
  gesture flag).
- Encrypt with TLS or switch the transfer to a WebRTC data channel.
- Show a live "held file" overlay in the preview window.

## Code map

| file | job |
|---|---|
| `grabdrop/gesture.py` | pure pose classifier + debouncer (unit tested) |
| `grabdrop/hands.py` | webcam + MediaPipe HandLandmarker wrapper |
| `grabdrop/discovery.py` | Zeroconf advertise/browse |
| `grabdrop/server.py` | receiver HTTP server |
| `grabdrop/client.py` | file sender |
| `grabdrop/sender.py` | gesture state machine (fist -> grab, open -> send) |
| `grabdrop/__main__.py` | CLI: receive / send / demo / selftest |
| `tests/` | unit tests for classifier, transfer, discovery |

## License and credits

Code: MIT, written for this project.
Hand model: Google's MediaPipe `hand_landmarker.task`, downloaded from
https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task
under the MediaPipe model license. MediaPipe, OpenCV, Zeroconf and
requests are open-source projects with their own licenses.
