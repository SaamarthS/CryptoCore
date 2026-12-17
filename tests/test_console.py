import os
import unittest
import xml.etree.ElementTree as ET

from integration.logisim import CIRCUITS, run
from scripts.build_circuits import Sheet


def run_console(**inputs):
    """Drive the exact manual switch locations and stop after 20 rising edges."""
    sheet = ET.parse(CIRCUITS / "CryptoCore.circ")
    fixture = Sheet()
    fixture.c = sheet.find("circuit")
    fixture.cells = 80
    for pin in list(fixture.c.findall("comp[@name='Pin']")):
        if pin.find("a[@name='output']") is not None:
            continue
        name = pin.find("a[@name='label']").get("val")
        pin.set("name", "Constant")
        ET.SubElement(pin, "a", name="value", val=hex(inputs.get(name, 0)))
    fixture.const("CLEAR_TEST", 0)
    previous = "ONE"
    for i in range(20):
        fixture.reg(previous, f"COUNT{i}", reset="CLEAR_TEST")
        previous = f"COUNT{i}"
    fixture.pin(previous, "halt")
    trace = run(sheet, "table,halt")
    return [[int(v.replace(" ", ""), 2) for v in row.split("\t")] for row in trace.splitlines()]


@unittest.skipUnless(os.getenv("CRYPTOCORE_SIM_TESTS") == "1", "requires Logisim")
class ConsoleTests(unittest.TestCase):
    def test_default(self):
        rows = run_console(START=1)
        edges = [r for r in rows if r[1]]
        self.assertEqual(len(edges), 20)
        self.assertEqual(edges[0][2:6], [0x52, 0, 0x52, 0xa6])
        self.assertEqual(edges[8][4], 0xf4)
        self.assertEqual(edges[9][3], 0xf4)
        self.assertEqual(edges[9][8], 1)
        self.assertEqual(edges[17][6:12], [0x52, 0, 0, 1, 1, 0])
        self.assertEqual(edges[17], edges[19])

    def test_fault(self):
        self.assertEqual(run_console(START=1, FLIP=1)[-1][6:12], [0x53, 0, 0, 1, 0, 1])

    def test_custom(self):
        end = run_console(START=1, CUSTOM=1, USERDATA=0x41, USERKEY=0x37)[-1]
        self.assertEqual(end[2:5], [0x41, 0x76, 0x41])
        self.assertEqual(end[9:12], [1, 1, 0])

    def test_zero_seed_and_reset(self):
        for pins in ({"CUSTOM": 1, "START": 1}, {"RESET": 1, "START": 1}, {}):
            end = run_console(**pins)[-1]
            self.assertEqual(end[0], int("CUSTOM" in pins))
            self.assertFalse(any(end[2:]))
