"""Tests for the minimal OSC encoder (packing + UDP round-trip)."""
import socket
import struct
import unittest

from arpforge.osc import OscOut, pack_message


class TestPack(unittest.TestCase):
    def test_pack_int_float_string(self):
        msg = pack_message("/test", (1, 2.5, "hi"))
        self.assertEqual(len(msg), 24)
        self.assertEqual(msg[:8], b"/test\x00\x00\x00")
        self.assertEqual(msg[8:12], b",ifs")
        self.assertEqual(struct.unpack(">i", msg[12:16])[0], 1)
        self.assertAlmostEqual(struct.unpack(">f", msg[16:20])[0], 2.5, places=5)
        self.assertEqual(msg[20:24], b"hi\x00\x00")

    def test_address_padding(self):
        msg = pack_message("/a", ())
        self.assertEqual(len(msg), 8)  # "/a" -> 4, ",", -> 4


class TestOscOut(unittest.TestCase):
    def test_udp_roundtrip(self):
        srv = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        srv.bind(("127.0.0.1", 0))
        port = srv.getsockname()[1]
        out = OscOut("127.0.0.1", port)
        out.send("/arp/note", 60, 100)
        data, _ = srv.recvfrom(1024)
        self.assertEqual(data, pack_message("/arp/note", (60, 100)))
        out.close()
        srv.close()


if __name__ == "__main__":
    unittest.main()
