import os
import unittest
import xml.etree.ElementTree as ET
from crypto.reference import PERM, SBOX, permute, round_keys
from integration.logisim import CIRCUITS, run


@unittest.skipUnless(os.getenv("CRYPTOCORE_SIM_TESTS") == "1", "requires Logisim")
class LabTests(unittest.TestCase):
    def test_truth_tables(self):
        for name, function, count in [
            ("SBox4", lambda x: SBOX[x], 16),
            ("Permutation", lambda x: permute(x, PERM), 256),
            ("RotateKey", lambda x: round_keys(x)[1], 256)
        ]:
            sheet = ET.parse(CIRCUITS / "teaching_lab.circ")
            sheet.find("main").set("name", name)
            lines = run(sheet, "table").splitlines()
            self.assertEqual(len(lines), count + 1)
            for line in lines[1:]:
                digits = "".join(line.split())
                width = (count - 1).bit_length()
                self.assertEqual(len(digits), 2 * width)
                value, output = int(digits[:width], 2), int(digits[width:], 2)
                self.assertEqual(output, function(value))

    def test_registers_on_rising_edge(self):
        from scripts.build_circuits import Sheet
        for name, expected in [("ByteRegister", 0x91), ("ShiftRegister", 0x80)]:
            sheet = ET.parse(CIRCUITS / "teaching_lab.circ")
            sheet.find("main").set("name", name)
            circuit = sheet.find(f"circuit[@name='{name}']")
            # Replace manual inputs with their test drivers at the original pin locations.
            values = {"D": 0x91, "EN": 1, "RESET": 0, "SERIAL": 1}
            for pin in list(circuit.findall("comp[@name='Pin']")):
                label = pin.find("a[@name='label']").get("val")
                if label == "result":
                    continue
                pin.set("name", "Clock" if label == "CLK" else "Constant")
                if label != "CLK":
                    ET.SubElement(pin, "a", name="value", val=hex(values[label]))
            fixture = Sheet()
            fixture.c = circuit
            fixture.cells = 12
            fixture.reg("EN", "stop_fixture", "EN")
            fixture.pin("stop_fixture", "halt")
            rows = run(sheet, "table,halt").splitlines()
            self.assertEqual([int(row.replace(" ", ""), 2) for row in rows], [0, expected])

    def test_reset_recovery(self):
        sheet = ET.parse(CIRCUITS / "lfsr_reset_test.circ")
        lines = run(sheet, "table,halt").splitlines()
        rows = [[int(f.replace(" ", ""), 2) for f in line.split("\t")] for line in lines]
        self.assertTrue(any(reset and not (byte or state or busy or done)
                            for byte, state, reset, clk, busy, done in rows))
        self.assertEqual(rows[-1], [1, 0x71, 0, 1, 0, 1])
        self.assertEqual(sum(clk and busy for _, _, _, clk, busy, _ in rows), 8)
