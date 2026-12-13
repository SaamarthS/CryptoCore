"""Generate editable Logisim 3.7.2 schematics. Named tunnels connect layout cells."""
from pathlib import Path
import xml.etree.ElementTree as ET

OUT = Path(__file__).resolve().parents[1] / "hardware" / "logisim"


def point(x, y):
    return f"({x},{y})"


class Sheet:
    def __init__(self):
        self.root = ET.Element("project", source="3.7.2", version="1.0")
        for number, name in enumerate(("Wiring", "Gates", "Plexers", "Arithmetic", "Memory", "I/O")):
            ET.SubElement(self.root, "lib", desc="#" + name, name=str(number))
        ET.SubElement(self.root, "main", name="main")
        self.c = ET.SubElement(self.root, "circuit", name="main")
        self.cells = 0

    def cell(self):
        i = self.cells
        self.cells += 1
        return 200 + i % 4 * 420, 100 + i // 4 * 170

    def comp(self, lib, kind, x, y, **attrs):
        node = ET.SubElement(self.c, "comp", lib=str(lib), name=kind, loc=point(x, y))
        for name, value in attrs.items():
            ET.SubElement(node, "a", name=name, val=str(value))
        return node

    def net(self, x, y, signal, width=1, facing="east"):
        self.comp(0, "Tunnel", x, y, label=signal, width=width, facing=facing)

    def const(self, name, value, width=1):
        x, y = self.cell()
        self.comp(0, "Constant", x, y, width=width, value=hex(value), label=name)
        self.net(x, y, name, width, "west")

    def pin(self, signal, label, width=1):
        x, y = self.cell()
        self.net(x, y, signal, width)
        self.comp(0, "Pin", x, y, label=label, width=width, facing="west",
                  output="true", appearance="classic")

    def gate(self, op, a, b, out, width=1):
        x, y = self.cell()
        self.comp(1, op + " Gate", x, y, inputs=2, size=50, width=width)
        left = x - (60 if op == "XOR" else 50)
        self.net(left, y - 20, a, width)
        self.net(left, y + 20, b, width)
        self.net(x, y, out, width, "west")

    def bus(self, name, bits):
        """Bidirectional fixed wiring. List names LSB first."""
        x, y = self.cell()
        n = len(bits)
        self.net(x, y, name, n)
        self.comp(0, "Splitter", x, y, incoming=n, fanout=n, appear="center", spacing=2)
        for i, bit in enumerate(bits):
            self.net(x + 20, y + (i - n // 2) * 20, bit, facing="west")

    def reg(self, d, q, enable="ONE", width=1, reset="RESET"):
        x, y = self.cell()
        self.comp(4, "Register", x, y, width=width, appearance="classic")
        self.net(x - 30, y, d, width)
        self.net(x - 30, y + 10, enable)
        self.net(x - 20, y + 20, "CLK", facing="north")
        self.net(x - 10, y + 20, reset, facing="north")
        self.net(x, y, q, width, "west")

    def mux(self, a, b, select, out):
        x, y = self.cell()
        self.comp(2, "Multiplexer", x, y, width=8, selloc="bl", enable="false", size=20)
        self.net(x - 20, y - 10, a, 8)
        self.net(x - 20, y + 10, b, 8)
        self.net(x - 10, y + 20, select, facing="north")
        self.net(x, y, out, 8, "west")

    def controller(self, steps, batch=False, reset_fixture=False):
        self.const("ONE", 1)
        self.const("START", 1)
        if reset_fixture:
            self.const("ZERO", 0)
            self.reg("ONE", "DELAY1", reset="ZERO")
            self.reg("DELAY1", "DELAY2", reset="ZERO")
            self.gate("XOR", "DELAY1", "DELAY2", "RESET")
        else:
            self.const("RESET", 0)
        x, y = self.cell()
        self.comp(0, "Clock", x, y)
        self.net(x, y, "CLK", facing="west")
        previous = "LOAD"
        for i in range(steps):
            self.reg(previous, f"T{i}")
            previous = f"T{i}"
        self.reg(previous, "DONE")
        busy = "T0"
        for i in range(1, steps):
            name = "BUSY" if i == steps - 1 else f"B{i}"
            self.gate("OR", busy, f"T{i}", name)
            busy = name
        self.gate("OR", "BUSY", "DONE", "ACTIVE")
        self.gate("XOR", "ACTIVE", "ONE", "READY")
        if batch:
            self.reg("ONE", "PRIMED")
            self.gate("AND", "PRIMED", "START", "ARMED")
        self.gate("AND", "READY", "ARMED" if batch else "START", "LOAD")

    def status(self, batch=False):
        self.pin("CLK", "clock_sample")
        self.pin("BUSY", "busy")
        self.pin("DONE", "done")
        self.pin("STOP" if batch else "DONE", "halt")

    def save(self, filename):
        ET.indent(self.root)
        OUT.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(self.root).write(OUT / filename, encoding="utf-8", xml_declaration=True)


def bits(prefix):
    return [f"{prefix}{i}" for i in range(8)]


def xor():
    s = Sheet()
    s.const("A", 0)
    s.const("B", 1)
    s.gate("XOR", "A", "B", "Y")
    s.pin("Y", "result")
    s.save("xor.circ")


def lfsr(batch=False, reset_fixture=False):
    s = Sheet()
    s.controller(8, batch, reset_fixture)
    s.const("SEED", 1, 8)
    if batch:
        batch_io(s)
        s.reg("ONE", "SEEN", "DONE")
        s.mux("SEED", "STATE", "SEEN", "LOADSEED")
    else:
        s.const("DATA", 0, 8)
    q, d = bits("Q"), bits("D")
    s.bus("STATE", q)
    s.bus("BYTE", d)
    s.gate("XOR", q[0], q[2], "X02")
    s.gate("XOR", q[3], q[4], "X34")
    s.gate("XOR", "X02", "X34", "FEEDBACK")
    s.gate("XOR", d[0], q[0], "MIXED")
    s.bus("SHIFTQ", q[1:] + ["FEEDBACK"])
    s.bus("SHIFTD", d[1:] + ["MIXED"])
    s.gate("OR", "LOAD", "BUSY", "WRITE")
    for shift, initial, selected, output in [
        ("SHIFTQ", "LOADSEED" if batch else "SEED", "NEXTQ", "STATE"), ("SHIFTD", "DATA", "NEXTD", "BYTE")
    ]:
        s.mux(shift, initial, "LOAD", selected)
        s.reg(selected, output, "WRITE", 8)
    s.pin("BYTE", "result", 8)
    s.pin("STATE", "state", 8)
    if reset_fixture:
        s.pin("RESET", "reset_sample")
    s.status(batch)
    s.save("lfsr_reset_test.circ" if reset_fixture else ("lfsr_batch.circ" if batch else "lfsr.circ"))


def rom(sheet, address, output, table, addr_width=8, data_width=8):
    """Asynchronous ROM. Its contents are fixed teaching data or input bytes."""
    x, y = sheet.cell()
    node = sheet.comp(4, "ROM", x - 120, y - 30, addrWidth=addr_width,
                      dataWidth=data_width, appearance="classic", label=output)
    contents = ET.SubElement(node, "a", name="contents")
    contents.text = f"addr/data: {addr_width} {data_width}\n" + " ".join(f"{v:x}" for v in table)
    sheet.net(x - 120, y - 20, address, addr_width)
    sheet.net(x + 120, y + 30, output, data_width, "west")


def substitution(sheet, source, target, inverse):
    # Independent nibble ROMs; the same substitution applies to each half.
    table = [12, 5, 6, 11, 9, 0, 10, 13, 3, 14, 15, 8, 4, 7, 1, 2]
    if inverse:
        table = [table.index(i) for i in range(16)]
    in_bits, out_bits = bits(source + "b"), bits(target + "b")
    sheet.bus(source, in_bits)
    for start in (0, 4):
        address, result = f"{source}_{start}", f"{target}_{start}"
        sheet.bus(address, in_bits[start:start + 4])
        rom(sheet, address, result, table, 4, 4)
        sheet.bus(result, out_bits[start:start + 4])
    sheet.bus(target, out_bits)


def batch_io(s):
    # Address advances on the edge leaving DONE, after the host-visible result.
    s.const("INC", 1, 8)
    x, y = s.cell()
    s.comp(3, "Adder", x, y, width=8)
    s.net(x - 40, y - 10, "ADDR", 8)
    s.net(x - 40, y + 10, "INC", 8)
    s.net(x - 20, y - 20, "RESETZERO")
    s.const("RESETZERO", 0)
    s.net(x, y, "NEXTADDR", 8, "west")
    s.reg("NEXTADDR", "ADDR", "DONE", 8)
    # 3.7.2 needs an address transition after --load to refresh RAM data at zero.
    s.const("PARK", 255, 8)
    s.mux("PARK", "ADDR", "PRIMED", "READADDR")
    x, y = s.cell()
    s.comp(4, "RAM", x - 120, y - 30, addrWidth=8, dataWidth=8,
           appearance="classic", enables="line", databus="bibus", label="INPUT_RAM")
    s.net(x - 120, y - 20, "READADDR", 8)
    s.net(x - 120, y, "RESETZERO")  # Disable writes during cipher execution.
    s.net(x + 120, y + 30, "DATA", 8, "west")
    rom(s, "ADDR", "LAST", [1], data_width=1)
    s.gate("AND", "LAST", "DONE", "STOP")


def spn(inverse=False):
    s = Sheet()
    s.controller(2, True)
    batch_io(s)
    s.const("KEY", 0, 8)
    s.reg("KEY", "K0", "LOAD", 8)
    k = bits("Kbit")
    s.bus("K0", k)
    s.bus("K1", k[-1:] + k[:-1])
    s.bus("K2", k[-2:] + k[:-2])
    s.reg("DATA", "INPUT", "LOAD", 8)
    s.gate("XOR", "INPUT", "K2" if inverse else "K0", "WHITE", 8)
    substitution(s, "WHITE", "SUB1", inverse)
    p = bits("Pbit")
    if inverse:
        s.gate("XOR", "SUB1", "K1", "MIX1", 8)
        s.bus("MIX1", p)
        s.bus("ROUND1", p[::2] + p[1::2])
    else:
        s.bus("SUB1", p)
        s.bus("PERM", [p[j] for j in (0, 4, 1, 5, 2, 6, 3, 7)])
        s.gate("XOR", "PERM", "K1", "ROUND1", 8)
    s.reg("ROUND1", "MID", "T0", 8)
    substitution(s, "MID", "SUB2", inverse)
    s.gate("XOR", "SUB2", "K0" if inverse else "K2", "LASTROUND", 8)
    s.reg("LASTROUND", "BYTE", "T1", 8)
    s.pin("BYTE", "result", 8)
    s.status(True)
    s.save("spn_inverse.circ" if inverse else "spn.circ")


if __name__ == "__main__":
    xor()
    lfsr()
    lfsr(True)
    lfsr(reset_fixture=True)
    spn()
    spn(True)
