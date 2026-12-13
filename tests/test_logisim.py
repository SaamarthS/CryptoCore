import os
import unittest
from crypto.reference import stream, spn
from integration.logisim import xor, simulate, transaction
from host.frame import encrypt, decrypt, SIMULATOR


@unittest.skipUnless(os.getenv("CRYPTOCORE_SIM_TESTS") == "1", "enable real JVM tests with CRYPTOCORE_SIM_TESTS=1")
class SimulatorTests(unittest.TestCase):
    def test_xor(self):
        for a, b, expected in [(0,0,0), (0,1,1), (1,0,1), (1,1,0)]:
            self.assertEqual(xor(a, b), expected)

    def test_continuation(self):
        self.assertEqual(transaction(b"\0", "LFSR", 1, False), (b"\x01", 0x71))
        data = bytes(range(256)) + b"end"
        self.assertEqual(simulate(data, "LFSR", 0xa6), stream(data, 0xa6)[0])

    def test_spn(self):
        data = bytes(range(256))
        for key in (0, 0xa6):
            cipher = simulate(data, "SPN", key)
            self.assertEqual(cipher, spn(data, key))
            self.assertEqual(simulate(cipher, "SPN", key, True), data)

    def test_authenticated_frames(self):
        for mode in ("LFSR", "SPN"):
            mac = bytes(range(32))
            data = b"\xffRVCE\0\x80"
            frame = encrypt(data, mode, 37, mac, SIMULATOR)
            self.assertEqual(frame, encrypt(data, mode, 37, mac))
            self.assertEqual(decrypt(frame, 37, mac, SIMULATOR), data)
