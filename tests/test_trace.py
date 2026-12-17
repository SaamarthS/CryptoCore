import os
import unittest

from crypto.reference import stream, spn
from integration.trace import capture


class TraceTests(unittest.TestCase):
    def test_validation(self):
        for data, key in [(b"", b"A"), (b"A", b"\x00"), (b"A", b"ab")]:
            with self.assertRaises(ValueError):
                capture("serial_lab", data, key)

    @unittest.skipUnless(os.getenv("CRYPTOCORE_SIM_TESTS") == "1", "requires Logisim")
    def test_serial_edges(self):
        for name in ("serial_lab", "lfsr_reset_test"):
            rows = capture(name, b"R", bytes([0xa6]))
            self.assertEqual(any(r["RESET"] for r in rows), name == "lfsr_reset_test")
            self.assertEqual(sum(r["CLK"] and r["BUSY"] for r in rows), 8)
            for before, after in zip(rows, rows[1:]):
                if before["BUSY"] and after["CLK"]:
                    self.assertEqual(after["STATE"], before["STATE"] >> 1 | before["FEEDBACK"] << 7)
                    self.assertEqual(after["BYTE"], before["BYTE"] >> 1 | before["MIXED"] << 7)
            self.assertEqual((bytes([rows[-1]["BYTE"]]), rows[-1]["STATE"]), stream(b"R", 0xa6))

    @unittest.skipUnless(os.getenv("CRYPTOCORE_SIM_TESTS") == "1", "requires Logisim")
    def test_round_probes(self):
        for mode in ("spn", "spn_inverse"):
            rows = capture(mode, b"R", b"A")
            self.assertEqual(rows[-1]["BYTE"], spn(b"R", 65, mode == "spn_inverse")[0])
            self.assertEqual(rows[5]["MID"], rows[3]["ROUND1"])
        rows = capture("aes128", bytes(range(0, 256, 17)), bytes(range(16)))
        self.assertEqual(len(rows), 22)
        state = lambda row: bytes(row[f"Q{i}"] for i in range(16)).hex()
        self.assertEqual(state(rows[3]), "89d810e8855ace682d1843d8cb128fe4")
        self.assertEqual(state(rows[-1]), "69c4e0d86a7b0430d8cdb78070b4c55a")
