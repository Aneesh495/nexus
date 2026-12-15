"""Exercise ordinary Nexus commands over an IPv6 loopback connection."""
import os
from pathlib import Path
import socket
import sys
import unittest

sys.path.insert(0, os.fspath(Path(__file__).resolve().parents[1] / "python"))
from nexus_client import NexusClient


class IPv6TransportTests(unittest.TestCase):
    def test_ping_over_ipv6_loopback(self):
        if not socket.has_ipv6:
            self.skipTest("IPv6 unavailable")
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as listener:
            try:
                listener.bind(("::1", 0))
            except OSError as exc:
                self.skipTest(f"IPv6 loopback unavailable: {exc}")
            listener.listen()
            listener.settimeout(2)
            client = NexusClient("::1", listener.getsockname()[1], timeout=2)
            try:
                client.connect()
                peer, _ = listener.accept()
                with peer:
                    # Queue the reply first so the test needs no worker thread.
                    peer.sendall(b"+PONG\r\n")
                    self.assertEqual(client.ping(), "PONG")
                    peer.settimeout(2)
                    with peer.makefile("rb") as received:
                        self.assertEqual(received.readline(), b"*1\r\n")
                        self.assertEqual(received.readline(), b"$4\r\n")
                        self.assertEqual(received.readline(), b"PING\r\n")
            finally:
                client.close()
            self.assertFalse(client.is_connected())


if __name__ == "__main__":
    unittest.main()
