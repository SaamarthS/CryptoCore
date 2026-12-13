"""Small independently probeable circuits for the viva, collected in one project."""
from copy import deepcopy
import xml.etree.ElementTree as ET
from scripts.build_circuits import OUT, Sheet, bits, rom


def input_pin(s, signal, width=1):
    x, y = s.cell()
    s.comp(0, "Pin", x, y, width=width, label=signal, appearance="classic", tristate="false")
    s.net(x, y, signal, width, "west")


def build():
    root = Sheet().root
    root.remove(root.find("circuit"))
    root.find("main").set("name", "XorUnit")

    def save(s, name):
        s.c.set("name", name)
        root.append(s.c)

    s = Sheet()
    input_pin(s, "A")
    input_pin(s, "B")
    s.gate("XOR", "A", "B", "Y")
    s.pin("Y", "result")
    save(s, "XorUnit")

    s = Sheet()
    input_pin(s, "A", 4)
    rom(s, "A", "S", [12, 5, 6, 11, 9, 0, 10, 13, 3, 14, 15, 8, 4, 7, 1, 2], 4, 4)
    s.pin("S", "result", 4)
    save(s, "SBox4")

    for name, order in [("Permutation", (0,4,1,5,2,6,3,7)), ("RotateKey", (7,0,1,2,3,4,5,6))]:
        s = Sheet()
        input_pin(s, "A", 8)
        nets = bits("W")
        s.bus("A", nets)
        s.bus("Y", [nets[i] for i in order])
        s.pin("Y", "result", 8)
        save(s, name)

    s = Sheet()
    for signal in ("CLK", "RESET", "EN"):
        input_pin(s, signal)
    input_pin(s, "D", 8)
    s.reg("D", "Q", "EN", 8)
    s.pin("Q", "result", 8)
    save(s, "ByteRegister")

    s = Sheet()
    for signal in ("CLK", "RESET", "EN", "SERIAL"):
        input_pin(s, signal)
    wires = bits("Qbit")
    s.bus("Q", wires)
    s.bus("D", wires[1:] + ["SERIAL"])
    s.reg("D", "Q", "EN", 8)
    s.pin("Q", "result", 8)
    save(s, "ShiftRegister")

    # The full sheets are included as selectable worked examples.
    for filename, name in [("lfsr", "StreamDatapath"), ("spn", "SPNEncrypt"), ("spn_inverse", "SPNDecrypt")]:
        c = deepcopy(ET.parse(OUT / (filename + ".circ")).find("circuit"))
        c.set("name", name)
        root.append(c)
    ET.indent(root)
    ET.ElementTree(root).write(OUT / "teaching_lab.circ", encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    build()
