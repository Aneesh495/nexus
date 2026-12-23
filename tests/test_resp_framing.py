"""A malformed frame cannot be allowed to poison the next request."""
import io
import sys
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from nexus_client import NexusClient, NexusClientError


class RespFramingTests(unittest.TestCase):
    def test_malformed_reply_disconnects_without_replaying(self):
        for body in (b"+OK\n", b"$3\r\nabcXX", b"#maybe\r\n", b"_notnull\r\n",
                     b"*-2\r\n", b"$-2\r\n", b":nope\r\n", b"+\xff\r\n",
                     b"?bad\r\n"):
            with self.subTest(body=body):
                first, second = MagicMock(), MagicMock()
                first.makefile.return_value = io.BytesIO(body)
                second.makefile.return_value = io.BytesIO(b"+PONG\r\n")
                with patch("nexus_client.socket.create_connection", side_effect=[first, second]) as connect:
                    with NexusClient() as client:
                        with self.assertRaises(NexusClientError):
                            client.incr("counter")
                        first.sendall.assert_called_once()
                        first.close.assert_called_once()
                        self.assertFalse(client.is_connected())
                        self.assertEqual(connect.call_count, 1)
                        self.assertEqual(client.ping(), "PONG")
                        self.assertEqual(connect.call_count, 2)

    def test_complete_error_preserves_connection(self):
        peer = MagicMock()
        peer.makefile.return_value = io.BytesIO(b"-ERR denied\r\n+PONG\r\n")
        with patch("nexus_client.socket.create_connection", return_value=peer) as connect:
            with NexusClient() as client:
                with self.assertRaisesRegex(NexusClientError, "ERR denied"):
                    client.incr("counter")
                self.assertTrue(client.is_connected())
                self.assertEqual(client.ping(), "PONG")
                self.assertEqual(connect.call_count, 1)


if __name__ == "__main__":
    unittest.main()
