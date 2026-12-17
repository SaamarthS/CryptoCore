"""Generate a single standalone Logisim project with three selectable engines."""
import xml.etree.ElementTree as ET
from scripts.build_circuits import Sheet, bits, point, rom, substitution
from scripts.build_console import Console
from scripts.build_aes import SBOX, DOUBLE, aes

INPUTS = ["CLK", "START", "RESET", "CUSTOM", "USERDATA", "USERKEY", "FLIP"]
OUTPUTS = ["PLAIN", "CIPHER", "RECOVERED", "BUSY", "DECRYPT", "DONE_ALL", "MATCH", "ERROR"]
WORDS = [f"{prefix}{i}" for prefix in ("INW", "CTW", "OUTW") for i in range(4)]
BYTE_NETS = {"USERDATA", "USERKEY", "PLAIN", "CIPHER", "RECOVERED"}


def width(net):
    return 32 if net in WORDS else 8 if net in BYTE_NETS else 1


class Engine(Console):
    def __init__(self, name):
        super().__init__()
        self.c.set("name", name)
        self.top = 730

    def cell(self):
        i = self.cells
        self.cells += 1
        return 210 + 400 * (i % 4), self.top + 190 * (i // 4)

    def section(self, label):
        self.top += ((self.cells + 3) // 4) * 190 + 100
        self.cells = 0
        self.caption(740, self.top - 120, label, 19)

    def reg(self, d, q, enable="ONE", width=1, reset="RESET"):
        x, y = self.cell()
        self.comp(4, "Register", x, y, width=width, appearance="classic")
        for name, dx, dy, left, bottom in [(d,-30,0,-90,-30), (enable,-30,10,-90,30),
                                            ("CLK",-20,20,-30,60), (reset,-10,20,50,60)]:
            bend = left if dx == -30 else dx
            if dx == -30:
                self.wire(x+dx, y+dy, x+bend)
            ET.SubElement(self.c, "wire", {"from": point(x+bend, y+dy), "to": point(x+bend, y+bottom)})
            if dx != -30:
                self.wire(x+bend, y+bottom, x+left)
            self.net(x+left, y+bottom, name, width if name == d else 1,
                     "east" if left < 0 else "west")
        self.wire(x, y, x+50)
        self.net(x+50, y, q, width, "west")

    def invert(self, src, dst):
        self.gate("XOR", src, "ONE", dst)

    def xor(self, a, b, out):
        self.gate("XOR", a, b, out, 8)

    def sequence(self, rounds):
        self.const("ONE", 1)
        self.const("ZERO8", 0, 8)
        self.const("MASK", 1, 8)
        self.mux("ZERO8", "MASK", "FLIP", "FAULT")
        self.reg("ONE", "STARTED", "START")
        self.invert("STARTED", "IDLE")
        self.gate("AND", "START", "IDLE", "LOAD")
        last = "LOAD"
        for phase in (["T"+str(i) for i in range(rounds)] + ["RELOAD"] +
                      ["D"+str(i) for i in range(rounds)]):
            self.reg(last, phase)
            last = phase
        self.reg("ONE", "DONE_ALL", last)
        self.reg("ONE", "RETURNING", "RELOAD")
        self.invert("DONE_ALL", "RUNNING")
        self.gate("AND", "STARTED", "RUNNING", "BUSY")
        self.gate("AND", "RETURNING", "RUNNING", "DECRYPT")
        self.invert("RETURNING", "FORWARD")
        self.gate("AND", "FORWARD", "BUSY", "ENCRYPT")
        self.invert("RELOAD", "NOT_RELOAD")
        self.gate("AND", "NOT_RELOAD", "ENCRYPT", "ROUND")
        self.gate("OR", "ROUND", "LOAD", "WRITE")

    def check(self, equal):
        self.invert(equal, "MISMATCH")
        self.gate("AND", "DONE_ALL", equal, "MATCH")
        self.gate("AND", "DONE_ALL", "MISMATCH", "ERROR")

    def word(self, name, lanes):
        x, y = self.cell()
        self.net(x, y, name, 32)
        mapping = {f"bit{i}": i // 8 for i in range(32)}
        self.comp(0, "Splitter", x, y, incoming=32, fanout=4, appear="center", spacing=3, **mapping)
        for i, lane in enumerate(reversed(lanes)):
            self.net(x + 20, y - 60 + 30*i, lane, 8, "west")


def spn_core():
    s = Engine("SPN")
    s.caption(740, 600, "Two-round SPN    /    Clock sequencer and return path", 20)
    s.sequence(2)
    s.section("Capture operands and rotate the key")
    s.mux("ZERO8", "USERDATA", "CUSTOM", "DATA")
    s.mux("ZERO8", "USERKEY", "CUSTOM", "KEY")
    s.reg("DATA", "PLAIN", "LOAD", 8)
    s.reg("KEY", "K0", "LOAD", 8)
    k = bits("KB")
    s.bus("K0", k)
    s.bus("K1", k[-1:] + k[:-1])
    s.bus("K2", k[-2:] + k[:-2])
    s.section("Encryption    /    Whiten, substitute, interleave and mix")
    s.xor("PLAIN", "K0", "WHITE")
    substitution(s, "WHITE", "SUB", False)
    p = bits("P")
    s.bus("SUB", p)
    s.bus("PERM", [p[j] for j in (0, 4, 1, 5, 2, 6, 3, 7)])
    s.xor("PERM", "K1", "MIX")
    s.reg("MIX", "MID", "T0", 8)
    substitution(s, "MID", "LAST", False)
    s.xor("LAST", "K2", "ENC")
    s.reg("ENC", "CIPHER", "T1", 8)
    s.section("Decryption    /    Undo the key XOR, permutation and substitutions")
    s.xor("CIPHER", "FAULT", "FAULTED")
    s.reg("FAULTED", "RX", "RELOAD", 8)
    s.xor("RX", "K2", "INV")
    substitution(s, "INV", "ISUB", True)
    s.xor("ISUB", "K1", "UNMIX")
    u = bits("U")
    s.bus("UNMIX", u)
    s.bus("UNPERM", u[::2]+u[1::2])
    s.reg("UNPERM", "BACK", "D0", 8)
    substitution(s, "BACK", "RAW", True)
    s.xor("RAW", "K0", "DEC")
    s.reg("DEC", "RECOVERED", "D1", 8)
    s.compare("PLAIN", "RECOVERED", "EQUAL")
    s.check("EQUAL")
    return s


def inverse_column(s, col):
    # InvMixColumns = MixColumns after adding 4*(a xor c), 4*(b xor d)
    # to the corresponding opposite byte pairs.
    base = 4 * col
    four = bytes(DOUBLE[DOUBLE[x]] for x in range(256))
    for i in (base, base + 1):
        s.xor(f"ADD{i}", f"ADD{i+2}", f"OPP{i}")
        rom(s, f"OPP{i}", f"FIX{i}", four)
    for i in range(base, base+4):
        s.xor(f"ADD{i}", f"FIX{base+i%2}", f"PRE{i}")
    for i in range(base, base+4):
        s.xor(f"PRE{i}", f"PRE{base+(i+1)%4}", f"PAIRDEC{i}")
    s.xor(f"PAIRDEC{base}", f"PAIRDEC{base+2}", f"SUM{col}")
    for i in range(base, base+4):
        rom(s, f"PAIRDEC{i}", f"DBL{i}", DOUBLE)
        s.xor(f"PRE{i}", f"SUM{col}", f"PART{i}")
        s.xor(f"PART{i}", f"DBL{i}", f"IMC{i}")
        s.mux(f"IMC{i}", f"ADD{i}", "D9", f"FINAL{i}")
        s.mux(f"FINAL{i}", f"INIT{i}", "RELOAD", f"DECIN{i}")
        s.reg(f"DECIN{i}", f"BACK{i}", "DECWRITE", 8)


def aes_core():
    s = Engine("AES128")
    s.caption(740, 600, "AES-128    /    Ten forward rounds, reload, ten inverse rounds", 20)
    s.sequence(10)
    s.section("FIPS 197 vector    /    CUSTOM replaces the leading byte of each operand")
    s.mux("ZERO8", "USERDATA", "CUSTOM", "DATA0")
    s.mux("ZERO8", "USERKEY", "CUSTOM", "KEY0")
    for i in range(16):
        s.reg(f"DATA{i}", f"SRC{i}", "LOAD", 8)
    s.section("Forward AES datapath    /    State, key expansion, column mixing and T9 bypass")
    aes(s)
    s.section("Reverse key schedule    /    Recover the previous word chain and round constant")
    s.gate("OR", "RELOAD", "DECRYPT", "DECWRITE")
    s.const("RC10", 0x36, 8)
    rom(s, "RBACK", "RPREV", bytes(DOUBLE.index(i) for i in range(256)))
    s.mux("RPREV", "RC10", "RELOAD", "RIN")
    s.reg("RIN", "RBACK", "DECWRITE", 8)
    for i in range(4, 16):
        s.xor(f"DK{i}", f"DK{i-4}", f"PK{i}")
    for i in range(4):
        rom(s, f"PK{12+(i+1)%4}", f"ROT{i}", SBOX)
        if i == 0:
            s.xor("ROT0", "RBACK", "ROT0RC")
        s.xor(f"DK{i}", f"ROT{i}" if i else "ROT0RC", f"PK{i}")
    s.section("Inverse ShiftRows, inverse S-box and AddRoundKey")
    inverse = bytes(SBOX.index(i) for i in range(256))
    s.xor("Q0", "FAULT", "CORRUPT")
    for i in range(16):
        s.mux(f"PK{i}", f"K{i}", "RELOAD", f"DKIN{i}")
        s.reg(f"DKIN{i}", f"DK{i}", "DECWRITE", 8)
        s.xor(f"Q{i}" if i else "CORRUPT", f"K{i}", f"INIT{i}")
        idx = (i - 4*(i%4)) % 16
        rom(s, f"BACK{idx}", f"ISB{i}", inverse)
        s.xor(f"ISB{i}", f"PK{i}", f"ADD{i}")
    s.section("Inverse MixColumns    /    D9 bypasses the field multipliers")
    for col in range(4):
        inverse_column(s, col)
    s.section("Full-block equality check    /    Four big-endian words per row")
    for i in range(16):
        s.compare(f"SRC{i}", f"BACK{i}", f"EQ{i}")
        if i:
            s.gate("AND", "EQ0" if i==1 else f"OK{i-1}", f"EQ{i}", f"OK{i}")
    s.check("OK15")
    for prefix, net in [("INW","SRC"),("CTW","Q"),("OUTW","BACK")]:
        for i in range(4):
            s.word(prefix+str(i), [net+str(i*4+j) for j in range(4)])
    return s

def lfsr_core():
    s = Console()
    s.import_core()
    s.c.set("name", "LFSR")
    s.sequencer()
    s.caption(570, 470, "Serial feedback    /    One byte, two passes, eight shifts per pass", 20)
    return s


def symbol(core, title, color, extra):
    """Explicit pin positions keep the top sheet stable across simulator versions."""
    c = core.c
    ET.SubElement(c, "a", name="appearance", val="custom")
    appearance = ET.SubElement(c, "appear")
    ET.SubElement(appearance, "rect", x="50", y="50", width="200", height="310",
                  fill="#f6f9fc", stroke=color, **{"stroke-width":"2"})
    ET.SubElement(appearance, "rect", x="50", y="50", width="200", height="40",
                  fill=color, stroke=color)

    def label(x, y, value, anchor, size=12, fill="#193142"):
        ET.SubElement(appearance, "text", x=str(x), y=str(y), fill=fill,
                      **{"text-anchor":anchor, "font-family":"SansSerif",
                         "font-size":str(size), "font-weight":"bold"}).text = value

    label(150, 76, title, "middle", 17, "#ffffff")
    for side, nets in enumerate([INPUTS, OUTPUTS, extra, ["PHASE"]]):
        for i, name in enumerate(nets):
            w = 10 if name == "PHASE" else 32 if name in WORDS else 8 if name in ("BYTE","STATE") else width(name)
            if side == 0:
                core.switch(150+i%4*280, 80+i//4*90, name, w)
            else:
                source = name
                if c.get("name") == "AES128":
                    source = {"PLAIN":"SRC0","CIPHER":"Q0","RECOVERED":"BACK0"}.get(name,name)
                row = {1: 230, 2: 350, 3: 230}[side] + (i//4)*60
                core.readout(1320 if side == 3 else 150+(i%4)*280, row, source, w)
            pin = c.findall("comp[@name='Pin']")[-1]
            if side:
                ET.SubElement(pin, "a", name="label", val="OUT_"+name)
            if side == 3:
                x, y = 230, 360
            elif side == 2:
                x, y = 70+10*i, 360
            else:
                x, y = (250 if side else 50), 110+i*30
                short = {"USERDATA":"DATA","USERKEY":"KEY","DONE_ALL":"DONE","RECOVERED":"BACK"}
                label(x-10 if side else x+10, y+4, short.get(name,name), "end" if side else "start")
            radius = 5 if side else 4
            ET.SubElement(appearance, "circ-port", x=str(x-radius), y=str(y-radius),
                          width=str(2*radius), height=str(2*radius), pin=pin.get("loc")[1:-1])
    ET.SubElement(appearance, "circ-anchor", facing="east", x="247", y="107", width="6", height="6")


class Panel(Console):
    def cell(self):
        i = self.cells
        self.cells += 1
        return 160+280*(i%4), 1050+150*(i//4)

    def route(self, x, y, end_x, end_y):
        ET.SubElement(self.c, "wire", {"from":point(x,y), "to":point(end_x,end_y)})

    def display(self, x, y, signal, w):
        self.net(x-30, y, signal, w)
        self.wire(x-30, y, x)
        self.comp(0, "Pin", x, y, output="true", facing="west", appearance="classic",
                  width=w, radix="16" if w>1 else "2")

    def module(self, core, index, title, color, extra):
        count = [8, 2, 10][index]
        phases = []
        if index:
            core.section("Active phase    /    Both passes share the same indicator bank")
        else:
            core.cells += 4
        core.const("LOW", 0)
        for j in range(count):
            if index:
                core.gate("OR", f"T{j}", f"D{j}", f"STEP{j}")
                phases.append(f"STEP{j}")
            else:
                phases.append(f"T{j}")
        core.bus("PHASE", phases + ["LOW"]*(10-count))
        symbol(core, title, color, extra)
        self.root.append(core.c)
        x, y = 130+380*index, 260
        ET.SubElement(self.c, "comp", name=core.c.get("name"), loc=point(x+200, y))
        inputs = ["CLK","GO",f"R{index}","USE","X","K","F"]
        for i, name in enumerate(inputs):
            row = y+30*i
            self.net(x-20, row, name, width(INPUTS[i]))
            self.wire(x-20, row, x)
        for i, name in enumerate(OUTPUTS):
            row = y+30*i
            self.wire(x+200, row, x+220)
            self.comp(0, "Pin", x+220, row, output="true", facing="west", appearance="classic",
                      width=width(name), radix="16" if width(name)==8 else "2")
        self.route(x+180,y+250,x+180,y+270)
        self.wire(x+180,y+270,x+240)
        self.net(x+240,y+270,f"P{index}",10,"west")
        for i, name in enumerate(extra):
            px = x+20+10*i
            if name in WORDS:
                # Split into two banks to clear the adjacent vertical word taps.
                dx = -20 if i < 6 else 20
                py = y+280+30*(i if i<6 else 11-i)
                self.route(px,y+250,px,py)
                self.wire(px,py,px+dx)
                self.net(px+dx,py,name,32,"east" if dx<0 else "west")
            else:
                py = y+280+40*i
                self.route(px,y+250,px,py)
                self.wire(px,py,px-30)
                self.net(px-30,py,name,1 if name=="INVALID" else 8)

    def panel(self):
        ET.SubElement(self.root, "lib", desc="#Base", name="6")
        toolbar = ET.SubElement(self.root, "toolbar")
        for tool in ("Poke Tool","Edit Tool","Wiring Tool","Text Tool"):
            ET.SubElement(toolbar, "tool", lib="6", name=tool)
        self.caption(580, 26, "CryptoCore     /     Digital cipher laboratory", 23)
        self.caption(580, 59, "MODE     00   LFSR          01   SPN          10   AES-128          11   idle       |       Set START high and tick CLK.", 15)
        self.comp(0,"Clock",60,110)
        self.net(90,110,"CLK",1,"west")
        self.wire(60,110,90)
        for x, name, net, w in [(240,"MODE","SEL",2),(400,"START","GO",1),(540,"RESET","RST",1),
                                (710,"CUSTOM","USE",1),(850,"FLIP","F",1),(980,"DATA","X",8),(1110,"KEY","K",8)]:
            self.comp(0,"Pin",x,110,appearance="classic",width=w,tristate="false",label=name,
                      radix="16" if w==8 else "2")
            self.wire(x,110,x+20)
            self.net(x+20,110,net,w,"west")
        self.caption(580, 160, "Pulse RESET for a new run.  CUSTOM replaces byte 0 of data and key.  FLIP toggles bit 0 before decryption.",14)
        self.module(lfsr_core(),0,"00    LFSR","#11665c",["INVALID","BYTE","STATE"])
        self.module(spn_core(),1,"01    SPN","#254c91",[])
        self.module(aes_core(),2,"10    AES-128","#663b84",WORDS)
        self.caption(540, 565, "LFSR registers   /   S0 to S9 show the active phase",15)
        for i, (net,w) in enumerate([("INVALID",1),("BYTE",8),("STATE",8)]):
            self.display(370+i*180,610,net,w)
        for i in range(10):
            x = 70 + i*80
            self.net(x-10, 670, f"S{i}")
            self.wire(x-10, 670, x+10)
            self.comp(0, "Pin", x+10, 670, output="true", facing="west", appearance="classic")
        self.caption(450,720,"AES-128    /    Full block in hexadecimal    /    Each word contains four bytes",16)
        for row, name in enumerate(["Input","Cipher / state","Return / state"]):
            self.caption(100,770+row*50,name)
            for col in range(4):
                self.display(290+col*235,770+row*50,WORDS[row*4+col],32)
        self.caption(580,920,"Read the final result when DONE is high.  MATCH compares all bits.  Open a core to inspect its gates.",14)
        self.caption(580,980,"Mode decoder    /    Hold unselected cores in reset",18)
        self.const("ONE",1)
        for i in range(3):
            x,y=self.cell()
            self.comp(3,"Comparator",x,y,width=2)
            self.net(x-40,y-10,"SEL",2)
            self.comp(0,"Constant",x-40,y+10,width=2,value=hex(i))
            self.net(x,y,f"SELECT{i}",1,"west")
            self.gate("XOR",f"SELECT{i}","ONE",f"OFF{i}")
            self.gate("OR","RST",f"OFF{i}",f"R{i}")

        self.gate("OR","P0","P1","P01",10)
        self.gate("OR","P01","P2","PHASE",10)
        self.bus("PHASE",[f"S{i}" for i in range(10)])


def build():
    panel = Panel()
    panel.panel()
    panel.save("CryptoCore.circ")


if __name__ == "__main__":
    build()
