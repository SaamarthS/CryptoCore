import os
import unittest
from crypto.gcm import aes_block, process, seal, open_frame
from host.frame import REFERENCE, SIMULATOR


class GCMTests(unittest.TestCase):
    def check_vectors(self, engine):
        key, iv = bytes(16), bytes(12)
        self.assertEqual(process(b"", key, iv, b"", engine).hex(), "58e2fccefa7e3061367f1d57a4e7455a")
        expected = bytes.fromhex("0388dace60b6a392f328c2b971b2fe78ab6e47d42cec13bdf53a67b21257bddf")
        self.assertEqual(process(bytes(16), key, iv, b"", engine), expected)
        self.assertEqual(process(expected, key, iv, b"", engine, True), bytes(16))

    def test_library(self):
        self.check_vectors(REFERENCE)
        key = bytes(range(16))
        first, second = (seal(b"RVCE", key, REFERENCE) for _ in range(2))
        self.assertNotEqual(first, second)
        self.assertEqual(open_frame(first, key, REFERENCE), b"RVCE")

    @unittest.skipUnless(os.getenv("CRYPTOCORE_SIM_TESTS") == "1", "requires Logisim")
    def test_simulated_aes(self):
        key = bytes(range(16))
        self.assertEqual(aes_block(bytes(range(0, 256, 17)), key).hex(),
                         "69c4e0d86a7b0430d8cdb78070b4c55a")
        self.check_vectors(SIMULATOR)
        message = bytes(range(27))
        frame = seal(message, key, SIMULATOR)
        self.assertEqual(open_frame(frame, key, REFERENCE), message)
        self.assertEqual(open_frame(frame, key, SIMULATOR), message)
        for index in (4, 16, -1):
            altered = bytearray(frame)
            altered[index] ^= 1
            with self.assertRaises(ValueError):
                open_frame(bytes(altered), key, SIMULATOR)
