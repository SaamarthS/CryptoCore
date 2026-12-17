"""Make the self-contained Logisim demonstrator from the verified serial core."""
import xml.etree.ElementTree as ET
from scripts.build_circuits import OUT, Sheet, point


class Console(Sheet):
    def cell(self):
        i = self.cells
        self.cells += 1
        return 180 + 280 * (i % 4), 1560 + 120 * (i // 4)

    def caption(self, x, y, label, size=15):
        self.comp(6, "Text", x, y, text=label, font=f"SansSerif bold {size}")

    def wire(self, x, y, target):
        ET.SubElement(self.c, "wire", {"from": point(x, y), "to": point(target, y)})

    def switch(self, x, y, net, width=1):
        self.comp(0, "Pin", x, y, appearance="classic", width=width,
                  tristate="false", label=net, radix="16" if width == 8 else "2")
        self.wire(x, y, x + 30)
        self.net(x + 30, y, net, width, "west")

    def readout(self, x, y, net, width=1):
        self.net(x - 30, y, net, width)
        self.wire(x - 30, y, x)
        self.comp(0, "Pin", x, y, appearance="classic", facing="west", width=width,
                  output="true", radix="16" if width == 8 else "2")

    def compare(self, a, b, result):
        x, y = self.cell()
        self.comp(3, "Comparator", x, y, width=8)
        self.net(x - 40, y - 10, a, 8)
        self.net(x - 40, y + 10, b, 8)
        self.net(x, y, result, facing="west")

    def import_core(self):
        original = ET.parse(OUT / "serial_lab.circ")
        self.root = original.getroot()
        self.c = self.root.find("circuit")
        # Keep the wired controller and serial registers. Replace fixed sources
        # and the old terminal pins with the interactive front panel.
        for element in list(self.c):
            for attr in ("loc", "from", "to"):
                if attr not in element.attrib:
                    continue
                x, y = map(int, element.get(attr)[1:-1].split(","))
                if y < 120 or y > 950 or element.get("name") == "Pin":
                    self.c.remove(element)
                    break
                element.set(attr, point(x, y + 430))
            else:
                label = element.find("a[@name='label']")
                if label is not None and label.get("val") == "LOAD" and x == 750:
                    label.set("val", "REQUEST")
        # Fan the clock and clear wires apart so the tunnel labels stay readable.
        for node in list(self.c.findall("comp")):
            x, y = map(int, node.get("loc")[1:-1].split(","))
            if node.get("name") == "Text" and y == 570:
                self.c.remove(node)
            if node.get("name") != "Tunnel":
                continue
            net = node.find("a[@name='label']").get("val")
            if net == "ONE" and y == 630:
                self.c.remove(node)
                self.comp(0, "Constant", x, y, value="0x1")
            if net in ("CLK", "RESET") and y in (640, 1080, 1300):
                offset = -30 if net == "CLK" else 30
                height = 40 if net == "CLK" else 70
                node.set("loc", point(x + offset, y + height))
                ET.SubElement(self.c, "wire", {"from": point(x, y), "to": point(x, y + height)})
                self.wire(x, y + height, x + offset)
            if net == "REQUEST" and x == 750:
                node.set("loc", point(x, y + 50))
                ET.SubElement(self.c, "wire", {"from": point(x, y), "to": point(x, y + 50)})
            if net == "ACTIVE" and x == 210:
                node.set("loc", point(x, y + 50))
                ET.SubElement(self.c, "wire", {"from": point(x, y), "to": point(x, y + 50)})
        # Remove the stub which previously fed the done pin.
        for wire in self.c.findall("wire"):
            if wire.get("to") == point(1070, 620):
                self.c.remove(wire)

    def controls(self):
        self.caption(480, 30, "CryptoCore    /    Serial cipher    /    Encrypt and recover", 21)
        self.caption(480, 65, "Poke START to 1. Tick the clock or enable auto-ticks. Pulse RESET to run again.")
        self.comp(0, "Clock", 70, 120)
        self.wire(70, 120, 100)
        self.net(100, 120, "CLK", facing="west")
        for x, name in [(250, "START"), (460, "RESET"), (690, "CUSTOM"), (910, "FLIP")]:
            self.switch(x, 120, name)
        self.caption(490, 170, "CUSTOM = 0 uses 52 and A6. Set CUSTOM = 1 for your own byte and nonzero seed.")
        self.switch(130, 220, "USERDATA", 8)
        self.switch(410, 220, "USERKEY", 8)
        self.readout(670, 220, "INVALID")
        self.readout(850, 220, "CLK")
        self.caption(490, 265, "Data path    /    52 becomes F4 and returns to 52. FLIP corrupts bit 0 before recovery.")
        for i, name in enumerate(["PLAIN", "CIPHER", "BYTE", "STATE", "RECOVERED"]):
            self.readout(100 + i * 200, 310, name, 8)
        for i, name in enumerate(["BUSY", "DECRYPT", "DONE_ALL", "MATCH", "ERROR"]):
            self.readout(100 + i * 200, 380, name)
        self.caption(490, 425, "Phase register    /    One active bit moves right on each processing edge.")
        for i in range(8):
            self.readout(70 + i * 120, 470, f"T{i}")
        self.caption(480, 520, "One-hot controller   /   T0 through T7   /   Scroll down for the XOR datapath", 14)

    def sequencer(self):
        self.caption(490, 1480, "Two-pass control    /    Input selection, storage and comparison", 18)
        self.const("ONE", 1)
        self.const("ZERO8", 0, 8)
        self.const("DEFAULTDATA", 0x52, 8)
        self.const("DEFAULTKEY", 0xa6, 8)
        self.mux("DEFAULTDATA", "USERDATA", "CUSTOM", "CHOSEN")
        self.mux("DEFAULTKEY", "USERKEY", "CUSTOM", "KEYIN")
        self.compare("KEYIN", "ZERO8", "INVALID")
        self.gate("XOR", "INVALID", "ONE", "VALID")
        self.gate("XOR", "PASS", "ONE", "FIRST")
        self.gate("AND", "REQUEST", "VALID", "ACCEPT")
        self.gate("AND", "ACCEPT", "FIRST", "BEGIN")
        self.gate("AND", "DONE", "FIRST", "RELOAD")
        self.gate("OR", "BEGIN", "RELOAD", "LOAD")
        self.reg("CHOSEN", "PLAIN", "BEGIN", 8)
        self.reg("KEYIN", "SAVEDKEY", "BEGIN", 8)
        self.reg("BYTE", "CIPHER", "RELOAD", 8)
        self.reg("ONE", "PASS", "RELOAD")
        self.const("MASK", 1, 8)
        self.mux("ZERO8", "MASK", "FLIP", "FAULT")
        self.gate("XOR", "BYTE", "FAULT", "RETURN", 8)
        self.mux("CHOSEN", "RETURN", "RELOAD", "DATA")
        self.mux("KEYIN", "SAVEDKEY", "RELOAD", "SEED")
        self.gate("AND", "PASS", "BUSY", "DECRYPT")
        self.gate("XOR", "BUSY", "ONE", "QUIET")
        self.gate("AND", "PASS", "QUIET", "DONE_ALL")
        self.mux("ZERO8", "BYTE", "DONE_ALL", "RECOVERED")
        self.compare("PLAIN", "BYTE", "EQUAL")
        self.gate("XOR", "EQUAL", "ONE", "UNEQUAL")
        self.gate("AND", "DONE_ALL", "EQUAL", "MATCH")
        self.gate("AND", "DONE_ALL", "UNEQUAL", "ERROR")


def build():
    s = Console()
    s.import_core()
    s.controls()
    s.sequencer()
    s.save("CryptoCore.circ")


if __name__ == "__main__":
    build()
