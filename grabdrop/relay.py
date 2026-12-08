"""Cloud relay client for grabdrop (works across any network)."""

from __future__ import annotations

import os
import time
from typing import Callable, Optional

import requests

from .server import _safe_name, _unique_path

DEFAULT_RELAY_URL = os.environ.get(
    "GRABDROP_RELAY_URL", "https://grabdrop-relay.vercel.app"
).rstrip("/")


def send_via_relay(
    room_code: str,
    file_path: str,
    relay_url: str = DEFAULT_RELAY_URL,
    timeout: float = 120.0,
) -> dict:
    """Upload a file to the cloud relay for the given room code."""
    if not os.path.isfile(file_path):
        raise FileNotFoundError(file_path)

    room = room_code.strip().upper()
    if not room:
        raise ValueError("room_code is required")

    filename = os.path.basename(file_path)
    size_bytes = os.path.getsize(file_path)
    base = relay_url.rstrip("/")

    r1 = requests.post(
        f"{base}/api/upload-url",
        json={"roomCode": room, "filename": filename, "sizeBytes": size_bytes},
        timeout=30,
    )
    r1.raise_for_status()
    info = r1.json()
    transfer_id = info["transferId"]
    upload_url = info["uploadUrl"]

    with open(file_path, "rb") as fh:
        r2 = requests.put(
            upload_url,
            data=fh,
            headers={
                "Content-Length": str(size_bytes),
                "Content-Type": "application/octet-stream",
            },
            timeout=timeout,
        )
    r2.raise_for_status()

    r3 = requests.post(
        f"{base}/api/commit",
        json={"transferId": transfer_id},
        timeout=30,
    )
    r3.raise_for_status()
    return {"transferId": transfer_id, "bytes": size_bytes, "saved": f"room:{room}/{filename}"}


def poll_once(
    room_code: str,
    save_dir: str,
    relay_url: str = DEFAULT_RELAY_URL,
    on_receive: Optional[Callable[[str, int], None]] = None,
) -> Optional[str]:
    """Check the cloud relay once for a pending file and download it."""
    room = room_code.strip().upper()
    if not room:
        return None

    base = relay_url.rstrip("/")
    r = requests.get(f"{base}/api/poll", params={"room": room}, timeout=20)
    r.raise_for_status()
    transfer = r.json().get("transfer")
    if not transfer:
        return None

    os.makedirs(save_dir, exist_ok=True)
    filename = _safe_name(transfer["filename"])
    dest = _unique_path(os.path.abspath(save_dir), filename)

    with requests.get(transfer["downloadUrl"], stream=True, timeout=120) as dl:
        dl.raise_for_status()
        with open(dest, "wb") as fh:
            for chunk in dl.iter_content(chunk_size=65536):
                if chunk:
                    fh.write(chunk)

    requests.post(
        f"{base}/api/ack",
        json={"transferId": transfer["id"]},
        timeout=20,
    ).raise_for_status()

    size = os.path.getsize(dest)
    if on_receive:
        on_receive(dest, size)
    return dest


def run_relay_receiver(
    room_code: str,
    save_dir: str,
    stop_event,
    relay_url: str = DEFAULT_RELAY_URL,
    on_receive: Optional[Callable[[str, int], None]] = None,
    on_error: Optional[Callable[[Exception], None]] = None,
    interval: float = 2.0,
) -> None:
    """Poll the cloud relay until stop_event is set."""
    while not stop_event.is_set():
        try:
            poll_once(room_code, save_dir, relay_url=relay_url, on_receive=on_receive)
        except Exception as exc:
            if on_error:
                on_error(exc)
        stop_event.wait(interval)
