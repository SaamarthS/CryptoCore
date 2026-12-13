import unittest
from crypto.reference import stream, spn
from host.frame import encrypt, decrypt, MODES

MAC = bytes(range(32))  # Public test fixture


class ReferenceTests(unittest.TestCase):
    def test_lfsr_known_answer(self):
        self.assertEqual(stream(bytes(1), 1), (bytes([1]), 0x71))

    def test_spn_known_answer(self):
        self.assertEqual(spn(bytes(1), 0), bytes([0x2c]))

    def test_all_spn_blocks_and_keys(self):
        inputs = bytes(range(256))
        for key in range(256):
            self.assertEqual(spn(spn(inputs, key), key, True), inputs)

    def test_stream_continuation(self):
        left, seed = stream(b"ab", 42)
        right, final = stream(b"c", seed)
        self.assertEqual((left + right, final), stream(b"abc", 42))

    def test_round_trips(self):
        for mode in MODES:
            for data in (b"", b"x", b"odd", bytes(range(256))):
                self.assertEqual(decrypt(encrypt(data, mode, 42, MAC), 42, MAC), data)

    def test_tampering(self):
        frame = encrypt(b"abc", "LFSR", 1, MAC)
        for index in range(len(frame)):
            altered = bytearray(frame)
            altered[index] ^= 1
            with self.assertRaises(ValueError):
                decrypt(bytes(altered), 1, MAC)

    def test_invalid_inputs(self):
        for mode, key, mac in (("LFSR", 0, MAC), ("SPN", 256, MAC),
                               ("SPN", -1, MAC), ("SPN", 1, b""), ("AES", 1, MAC)):
            with self.assertRaises(ValueError):
                encrypt(b"", mode, key, mac)
        with self.assertRaises(ValueError):
            decrypt(b"", 1, MAC)
        with self.assertRaises(ValueError):
            decrypt(encrypt(b"x", "SPN", 7, MAC), 8, MAC)
