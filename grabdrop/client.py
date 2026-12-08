"""Send a file to a receiver over plain HTTP POST."""

from __future__ import annotations

import os
import urllib.parse

import requests


def send_file(base_url: str, path: str, timeout: float = 60.0) -> dict:
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    name = urllib.parse.quote(os.path.basename(path))
    url = f"{base_url}/upload/{name}"
    size = os.path.getsize(path)
    with open(path, "rb") as fh:
        resp = requests.post(
            url,
            data=fh,
            headers={"Content-Length": str(size),
                     "Content-Type": "application/octet-stream"},
            timeout=timeout,
        )
    resp.raise_for_status()
    return resp.json()


def health(base_url: str, timeout: float = 5.0) -> bool:
    try:
        return requests.get(f"{base_url}/health", timeout=timeout).text.strip() == "ok"
    except requests.RequestException:
        return False
