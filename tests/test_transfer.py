import hashlib
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from grabdrop.client import health, send_file
from grabdrop.server import ReceiveServer


class TestTransfer(unittest.TestCase):
    def test_roundtrip_bytes_identical(self):
        payload = os.urandom(2 * 1024 * 1024)  # 2 MB random binary
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "blob.bin")
            with open(src, "wb") as fh:
                fh.write(payload)
            got = []
            server = ReceiveServer(directory=os.path.join(tmp, "rx"), port=0,
                                   on_receive=lambda p, s: got.append((p, s)))
            server.start()
            try:
                url = f"http://127.0.0.1:{server.port}"
                self.assertTrue(health(url))
                result = send_file(url, src)
                with open(result["saved"], "rb") as fh:
                    received = fh.read()
                self.assertEqual(hashlib.sha256(received).hexdigest(),
                                 hashlib.sha256(payload).hexdigest())
                self.assertEqual(result["bytes"], len(payload))
            finally:
                server.stop()

    def test_name_collision_gets_unique_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "a.txt")
            with open(src, "w") as fh:
                fh.write("x")
            server = ReceiveServer(directory=os.path.join(tmp, "rx"), port=0)
            server.start()
            try:
                url = f"http://127.0.0.1:{server.port}"
                first = send_file(url, src)["saved"]
                second = send_file(url, src)["saved"]
                self.assertNotEqual(first, second)
                self.assertTrue(os.path.exists(first))
                self.assertTrue(os.path.exists(second))
            finally:
                server.stop()

    def test_path_traversal_is_sanitized(self):
        with tempfile.TemporaryDirectory() as tmp:
            server = ReceiveServer(directory=os.path.join(tmp, "rx"), port=0)
            server.start()
            try:
                url = f"http://127.0.0.1:{server.port}"
                # basename() strips the traversal; file must land inside dir
                import requests
                resp = requests.post(url + "/upload/..%2F..%2Fevil.txt",
                                     data=b"nope",
                                     headers={"Content-Length": "4"})
                self.assertEqual(resp.status_code, 200)
                saved = resp.json()["saved"]
                self.assertTrue(saved.startswith(server.directory))
                self.assertFalse(os.path.exists(os.path.join(tmp, "evil.txt")))
            finally:
                server.stop()


if __name__ == "__main__":
    unittest.main()
