"""Exercise the same selector, data pins and result displays as the desktop demo."""
import os
import unittest
import xml.etree.ElementTree as ET

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from crypto.reference import spn
from integration.logisim import CIRCUITS, run
from scripts.build_circuits import Sheet


def run_console(**inputs):
    sheet = ET.parse(CIRCUITS / "CryptoCore.circ")
    fixture = Sheet()
    fixture.c = sheet.find("circuit")
    fixture.cells = 80
    for pin in fixture.c.findall("comp[@name='Pin']"):
        if pin.find("a[@name='output']") is not None:
            continue
        name = pin.find("a[@name='label']").get("val")
        pin.set("name", "Constant")
        ET.SubElement(pin, "a", name="value", val=hex(inputs.get(name, 0)))
    fixture.const("CLEAR_TEST", 0)
    previous = "ONE"
    for i in range(24):
        fixture.reg(previous, f"COUNT{i}", reset="CLEAR_TEST")
        previous = f"COUNT{i}"
    fixture.pin("CLK", "clock_sample")
    fixture.pin(previous, "halt")
    rows = []
    for row in run(sheet, "table,halt").splitlines():
        fields = [int(v.replace(" ", ""), 2) for v in row.split("\t")]
        if fields[-1]:
            rows.append(fields[:-1])
    if len(rows) != 24 or any(len(r) != 49 for r in rows):
        raise AssertionError("Incomplete front panel capture")
    return rows


def outputs(row, mode):
    # TTY enumerates the three columns left-to-right for each signal.
    return row[mode:24:3]


def block(row, n):
    start = 37 + 4*n
    return b"".join(word.to_bytes(4, "big") for word in row[start:start+4])


@unittest.skipUnless(os.getenv("CRYPTOCORE_SIM_TESTS") == "1", "requires Logisim")
class ConsoleTests(unittest.TestCase):
    def test_default(self):
        for mode, rounds, plain, cipher in [(0,8,0x52,0xf4), (1,2,0,0x2c), (2,10,0,0x69)]:
            with self.subTest(mode=mode):
                rows = run_console(START=1, MODE=mode)
                for i in range(rounds):
                    for offset in (0, rounds+1):
                        self.assertEqual(rows[i+offset][27:37], [int(i==j) for j in range(10)])
                self.assertEqual(outputs(rows[rounds+1], mode)[4], 1)
                end = rows[2*rounds+1]
                self.assertEqual(outputs(end, mode), [plain,cipher,plain,0,0,1,1,0])
                self.assertEqual(end, rows[-1])
                for other in set(range(3)) - {mode}:
                    self.assertFalse(any(outputs(end, other)))
                if mode == 0:
                    self.assertEqual(rows[0][25:27], [0x52,0xa6])
                    self.assertEqual(rows[8][25], 0xf4)
                if mode == 2:
                    self.assertEqual(block(end, 1).hex(), "69c4e0d86a7b0430d8cdb78070b4c55a")
                    self.assertEqual(block(end, 2), bytes(range(0,256,17)))

    def test_fault(self):
        for mode in range(3):
            end = run_console(START=1, MODE=mode, FLIP=1)[-1]
            self.assertEqual(outputs(end, mode)[5:], [1,0,1])
            if mode == 0:
                self.assertEqual(outputs(end, mode)[2], 0x53)
            if mode == 2:
                damaged = bytearray(block(end, 1))
                damaged[0] ^= 1
                aes = Cipher(algorithms.AES(bytes(range(16))), modes.ECB())
                self.assertEqual(block(end, 2), aes.decryptor().update(bytes(damaged)))

    def test_custom(self):
        for mode in range(3):
            end = run_console(START=1, MODE=mode, CUSTOM=1, DATA=0x41, KEY=0x37)[-1]
            result = outputs(end, mode)
            self.assertEqual(result[5:], [1,1,0])
            if mode == 2:
                key = bytes([0x37, *range(1,16)])
                plaintext = b"A" + bytes(range(17,256,17))
                aes = Cipher(algorithms.AES(key), modes.ECB())
                self.assertEqual(block(end, 1), aes.encryptor().update(plaintext))
                self.assertEqual(block(end, 2), plaintext)
            else:
                expected = 0x76 if mode == 0 else spn(b"A", 0x37)[0]
                self.assertEqual(result[:3], [0x41,expected,0x41])

    def test_zero_seed_and_reset(self):
        for pins in ({"CUSTOM":1,"START":1}, {"RESET":1,"START":1}, {"MODE":3,"START":1}, {}):
            end = run_console(**pins)[-1]
            self.assertEqual(end[24], int("CUSTOM" in pins))
            self.assertFalse(any(end[:24]+end[25:]))
