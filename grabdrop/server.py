"""Receive-side HTTP server.

Endpoints:
  GET  /health            -> "ok"
  GET  /info              -> {"name": ...}
  POST /upload/<name>     -> raw request body saved under the receive dir

Deliberately plain HTTP on the LAN: fine for a demo on a trusted network,
not encrypted (see README limits).
"""

from __future__ import annotations

import json
import os
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Optional

DEFAULT_PORT = 8765


def _safe_name(name: str) -> str:
    name = os.path.basename(name).strip() or "file"
    return name.replace("\x00", "")


def _unique_path(directory: str, filename: str) -> str:
    path = os.path.join(directory, filename)
    if not os.path.exists(path):
        return path
    stem, ext = os.path.splitext(filename)
    i = 1
    while True:
        candidate = os.path.join(directory, f"{stem}-{i}{ext}")
        if not os.path.exists(candidate):
            return candidate
        i += 1


class _Handler(BaseHTTPRequestHandler):
    server_version = "grabdrop/0.1"

    def log_message(self, fmt, *args):  # quiet; the app prints its own lines
        pass

    @property
    def app(self):
        return self.server.app_state  # type: ignore[attr-defined]

    def _send(self, code: int, body: bytes, content_type: str = "text/plain"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, b"ok")
        elif self.path == "/info":
            self._send(200, json.dumps({"name": self.app["name"]}).encode(),
                       "application/json")
        else:
            self._send(404, b"not found")

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        if not parsed.path.startswith("/upload/"):
            self._send(404, b"not found")
            return
        raw_name = urllib.parse.unquote(parsed.path[len("/upload/"):])
        filename = _safe_name(raw_name)
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            self._send(400, b"missing Content-Length")
            return
        dest = _unique_path(self.app["directory"], filename)
        remaining = length
        with open(dest, "wb") as fh:
            while remaining > 0:
                chunk = self.rfile.read(min(1 << 16, remaining))
                if not chunk:
                    break
                fh.write(chunk)
                remaining -= len(chunk)
        size = os.path.getsize(dest)
        self.app["on_receive"](dest, size)
        self._send(200, json.dumps({"saved": dest, "bytes": size}).encode(),
                   "application/json")


class ReceiveServer:
    def __init__(self, directory: str, port: int = DEFAULT_PORT,
                 name: Optional[str] = None, on_receive=None):
        import socket
        os.makedirs(directory, exist_ok=True)
        self.directory = os.path.abspath(directory)
        self.name = name or socket.gethostname()
        self._on_receive = on_receive or (lambda path, size: None)
        self.httpd = ThreadingHTTPServer(("0.0.0.0", port), _Handler)
        self.httpd.app_state = {  # type: ignore[attr-defined]
            "directory": self.directory,
            "name": self.name,
            "on_receive": self._on_receive,
        }
        self._thread: Optional[threading.Thread] = None

    @property
    def port(self) -> int:
        return self.httpd.server_address[1]

    def start(self) -> None:
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._thread:
            self._thread.join(timeout=5)
