"""Tests for the minimal OSC encoder (packing + UDP round-trip)."""
import socket
import struct
import time
import unittest

from arpforge.osc import OscIn, OscOut, pack_message, unpack_message


class TestPack(unittest.TestCase):
    def test_pack_int_float_string(self):
        msg = pack_message("/test", (1, 2.5, "hi"))
        self.assertEqual(len(msg), 28)
        self.assertEqual(msg[:8], b"/test\x00\x00\x00")
        self.assertEqual(msg[8:16], b",ifs\x00\x00\x00\x00")
        self.assertEqual(struct.unpack(">i", msg[16:20])[0], 1)
        self.assertAlmostEqual(struct.unpack(">f", msg[20:24])[0], 2.5, places=5)
        self.assertEqual(msg[24:28], b"hi\x00\x00")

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


class TestUnpack(unittest.TestCase):
    def test_roundtrip_int_float_string(self):
        addr, args = unpack_message(pack_message("/x", (1, 2.5, "hi")))
        self.assertEqual(addr, "/x")
        self.assertEqual(args[0], 1)
        self.assertAlmostEqual(args[1], 2.5, places=5)
        self.assertEqual(args[2], "hi")

    def test_roundtrip_note(self):
        addr, args = unpack_message(pack_message("/arp/note", (60, 100)))
        self.assertEqual(addr, "/arp/note")
        self.assertEqual(args, [60, 100])

    def test_garbage_returns_none(self):
        self.assertIsNone(unpack_message(b"\x00\x01\x02"))


class TestOscIn(unittest.TestCase):
    def test_poll_receives(self):
        oscin = OscIn(port=0)
        out = OscOut("127.0.0.1", oscin.port)
        out.send("/arp/note", 60, 100)
        time.sleep(0.1)
        msgs = oscin.poll()
        self.assertTrue(any(a == "/arp/note" and args == [60, 100]
                            for a, args in msgs))
        out.close()
        oscin.close()


if __name__ == "__main__":
    unittest.main()
