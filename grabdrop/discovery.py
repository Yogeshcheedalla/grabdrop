"""LAN discovery with Zeroconf (mDNS).

Receivers advertise a `_grabdrop._tcp.local.` service; senders browse for
a few seconds and pick one. Works on ordinary Wi-Fi where multicast is
allowed (most home networks; some office/campus networks block mDNS).
"""

from __future__ import annotations

import socket
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

SERVICE_TYPE = "_grabdrop._tcp.local."


@dataclass
class Receiver:
    name: str
    host: str
    port: int

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"


def _local_hostname() -> str:
    return socket.gethostname()


def _local_addresses() -> list:
    """IPv4 addresses to advertise. Primary interface via a UDP connect
    (no traffic is actually sent), loopback as a fallback."""
    addrs = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("192.0.2.1", 80))  # TEST-NET-1, never sent
            addrs.append(s.getsockname()[0])
        finally:
            s.close()
    except OSError:
        pass
    if not addrs:
        addrs.append("127.0.0.1")
    return [socket.inet_aton(a) for a in addrs]


class Advertiser:
    def __init__(self, name: str, port: int):
        from zeroconf import ServiceInfo, Zeroconf

        self.name = name or _local_hostname()
        self.port = port
        self.zc = Zeroconf()
        self.info = ServiceInfo(
            SERVICE_TYPE,
            f"{self.name}.{SERVICE_TYPE}",
            port=port,
            properties={"version": "0.1"},
            addresses=_local_addresses(),
            server=f"{_local_hostname()}.local.",
        )

    def __enter__(self) -> "Advertiser":
        self.zc.register_service(self.info)
        return self

    def __exit__(self, *exc) -> None:
        self.zc.unregister_service(self.info)
        self.zc.close()


class _Collector:
    def __init__(self):
        self.found: Dict[str, Receiver] = {}

    # zeroconf ServiceListener API
    def add_service(self, zc, service_type, name):
        info = zc.get_service_info(service_type, name, timeout=2000)
        if not info:
            return
        addrs = info.parsed_addresses()
        if not addrs:
            return
        short = name[: -len("." + SERVICE_TYPE)]
        self.found[short] = Receiver(name=short, host=addrs[0], port=info.port)

    def update_service(self, zc, service_type, name):
        self.add_service(zc, service_type, name)

    def remove_service(self, zc, service_type, name):
        short = name[: -len("." + SERVICE_TYPE)]
        self.found.pop(short, None)


def browse(timeout: float = 3.0) -> List[Receiver]:
    """Look for receivers on the LAN for `timeout` seconds."""
    from zeroconf import ServiceBrowser, Zeroconf

    zc = Zeroconf()
    collector = _Collector()
    browser = ServiceBrowser(zc, SERVICE_TYPE, collector)
    try:
        time.sleep(timeout)
    finally:
        browser.cancel()
        zc.close()
    return list(collector.found.values())


def pick(receivers: List[Receiver], name: Optional[str] = None) -> Optional[Receiver]:
    if name:
        for r in receivers:
            if r.name == name:
                return r
        return None
    return receivers[0] if receivers else None
