import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from grabdrop.discovery import Advertiser, browse, pick


class TestDiscovery(unittest.TestCase):
    def test_advertise_and_browse_localhost(self):
        # mDNS on loopback works on most Linux/macOS dev machines; if the
        # sandbox blocks multicast this test fails there but passes on a
        # normal LAN (which is the real use case).
        with Advertiser("grabdrop-test-node", 18999):
            found = browse(timeout=4.0)
        names = [r.name for r in found]
        self.assertIn("grabdrop-test-node", names)

    def test_pick_by_name(self):
        from grabdrop.discovery import Receiver
        rs = [Receiver("a", "10.0.0.1", 1), Receiver("b", "10.0.0.2", 2)]
        self.assertEqual(pick(rs, "b").name, "b")
        self.assertIsNone(pick(rs, "zzz"))
        self.assertEqual(pick(rs).name, "a")


if __name__ == "__main__":
    unittest.main()
