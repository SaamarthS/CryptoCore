"""A compact, wired version of the serial datapath for classroom projection."""
import xml.etree.ElementTree as ET
from scripts.build_circuits import Sheet, point


def build():
    s = Sheet()
    ET.SubElement(s.root, "lib", desc="#Base", name="6")
    toolbar = ET.SubElement(s.root, "toolbar")
    for tool in ("Poke Tool", "Edit Tool", "Wiring Tool", "Text Tool"):
        ET.SubElement(toolbar, "tool", lib="6", name=tool)

    def wire(x, y, end_x, end_y):
        ET.SubElement(s.c, "wire", {"from": point(x, y), "to": point(end_x, end_y)})

    def title(x, y, text):
        s.comp(6, "Text", x, y, text=text, font="SansSerif bold 16")

    def source(x, y, name, value, width=1):
        s.comp(0, "Constant", x, y, width=width, value=hex(value), label=name)
        wire(x, y, x + 40, y)
        s.net(x + 40, y, name, width, "west")

    def indicator(x, y, name, width=1):
        s.comp(0, "Pin", x, y, output="true", facing="west", width=width,
               appearance="classic", label=name)

    def gate(x, y, kind, a, b, result):
        s.comp(1, kind + " Gate", x, y, size=50, inputs=2)
        for offset, signal in [(-20, a), (20, b)]:
            if signal:
                s.net(x - 100, y + offset, signal)
                wire(x - 100, y + offset, x - (60 if kind == "XOR" else 50), y + offset)
        if result:
            wire(x, y, x + 40, y)
            s.net(x + 40, y, result, facing="west")

    title(210, 30, "CLOCK  /  INPUTS")
    s.comp(0, "Clock", 70, 80)
    wire(70, 80, 110, 80)
    s.net(110, 80, "CLK", facing="west")
    source(220, 80, "START", 1)
    source(370, 80, "RESET", 0)
    source(540, 80, "SEED", 0xa6, 8)
    source(710, 80, "DATA", 0x52, 8)
    source(880, 80, "ONE", 1)
    title(230, 140, "ONE-HOT CONTROLLER  /  T0 THROUGH T7")
    s.net(50, 190, "LOAD")
    last = 50
    for i in range(9):
        x = 130 + 110 * i
        wire(last, 190, x - 30, 190)
        s.comp(4, "Register", x, 190, width=1, appearance="classic")
        s.net(x - 30, 200, "ONE")
        s.net(x - 20, 210, "CLK", facing="north")
        s.net(x - 10, 210, "RESET", facing="north")
        wire(x, 190, x + 20, 190)
        wire(x + 20, 190, x + 20, 160)
        s.net(x + 20, 160, f"T{i}" if i < 8 else "DONE", facing="south")
        last = x + 20
    indicator(1070, 190, "done")
    wire(last, 190, 1070, 190)
    for i in range(1, 8):
        x = 150 + (i - 1) * 140
        s.comp(1, "OR Gate", x, 330, size=50, inputs=2)
        if i == 1:
            s.net(x - 90, 310, "T0")
            wire(x - 90, 310, x - 50, 310)
        else:
            wire(x - 140, 330, x - 100, 330)
            wire(x - 100, 330, x - 100, 310)
            wire(x - 100, 310, x - 50, 310)
        s.net(x - 80, 350, f"T{i}")
        wire(x - 80, 350, x - 50, 350)
    wire(990, 330, 1050, 330)
    s.net(1050, 330, "BUSY", facing="west")
    gate(170, 430, "OR", "BUSY", "DONE", "ACTIVE")
    gate(440, 430, "XOR", "ACTIVE", "ONE", "READY")
    gate(710, 430, "AND", "READY", "START", "LOAD")
    gate(980, 430, "OR", "LOAD", "BUSY", "WRITE")
    title(200, 510, "FEEDBACK  /  XOR TAPS")
    gate(170, 580, "XOR", "Q0", "Q2", None)
    gate(170, 680, "XOR", "Q3", "Q4", None)
    for y, target in [(580, 610), (680, 650)]:
        wire(170, y, 230, y)
        wire(230, y, 230, target)
        wire(230, target, 300, target)
    gate(360, 630, "XOR", None, None, "FEEDBACK")
    gate(170, 830, "XOR", "D0", "Q0", "MIXED")
    title(800, 510, "LOAD MUX  /  SHIFT REGISTERS")
    for y, prefix, initial, serial, output in [
        (630, "Q", "SEED", "FEEDBACK", "STATE"),
        (850, "D", "DATA", "MIXED", "BYTE")
    ]:
        s.comp(0, "Splitter", 640, y - 10, facing="west", incoming=8, fanout=8,
               appear="center", spacing=2)
        for i in range(8):
            row = y - 90 + 20 * i
            s.net(580, row, f"{prefix}{i+1}" if i < 7 else serial)
            wire(580, row, 620, row)
        wire(640, y - 10, 720, y - 10)
        s.net(670, y + 10, initial, 8)
        wire(670, y + 10, 720, y + 10)
        s.comp(2, "Multiplexer", 740, y, width=8, selloc="bl", enable="false", size=20)
        s.net(730, y + 20, "LOAD", facing="north")
        wire(740, y, 820, y)
        s.comp(4, "Register", 850, y, width=8, appearance="classic")
        s.net(820, y + 10, "WRITE")
        s.net(830, y + 20, "CLK", facing="north")
        s.net(840, y + 20, "RESET", facing="north")
        wire(850, y, 910, y)
        wire(910, y, 910, y - 50)
        s.net(910, y - 50, output, 8, "south")
        wire(910, y, 970, y)
        s.comp(0, "Splitter", 970, y, incoming=8, fanout=8, appear="center", spacing=2)
        for i in range(8):
            row = y - 80 + i * 20
            wire(990, row, 1040, row)
            s.net(1040, row, f"{prefix}{i}", facing="west")
    for i, name in enumerate(["STATE", "BYTE", "CLK", "BUSY", "DONE"]):
        x = 110 + i * 220
        width = 8 if i < 2 else 1
        s.net(x, 1010, name, width)
        wire(x, 1010, x + 50, 1010)
        indicator(x + 50, 1010, "halt" if name == "DONE" else name.lower() + "_out", width)
    s.save("serial_lab.circ")


if __name__ == "__main__":
    build()
