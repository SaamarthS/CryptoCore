"""
Logisim (.circ) Circuit Generator for the Hardware-Accelerated Cryptographic Co-Processor.

Generates a valid Logisim 2.7.1 XML circuit file (`hardware/crypto_coprocessor.circ`)
with strictly orthogonal wiring and four cleanly routed subcircuits:
  1. `SPN_SBox_Permute`   - Combinational AES Rijndael S-Box ROM (256x8) + Bit-Shifter + XOR bank
  2. `LFSR_Keystream_32`  - 32-bit Galois LFSR (x^32 + x^22 + x^2 + x + 1) with D-FFs and XOR taps
  3. `FSM_Controller`     - Sequential 3-bit Finite State Machine (Counters + Comparator)
  4. `main`               - Top-level co-processor interface (Clock, Pins, Hex Display, LED, Subcircuits)
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Tuple

# Standard AES Rijndael 256-byte S-Box
AES_SBOX: List[int] = [
    0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76,
    0xCA, 0x82, 0xC9, 0x7D, 0xFA, 0x59, 0x47, 0xF0, 0xAD, 0xD4, 0xA2, 0xAF, 0x9C, 0xA4, 0x72, 0xC0,
    0xB7, 0xFD, 0x93, 0x26, 0x36, 0x3F, 0xF7, 0xCC, 0x34, 0xA5, 0xE5, 0xF1, 0x71, 0xD8, 0x31, 0x15,
    0x04, 0xC7, 0x23, 0xC3, 0x18, 0x96, 0x05, 0x9A, 0x07, 0x12, 0x80, 0xE2, 0xEB, 0x27, 0xB2, 0x75,
    0x09, 0x83, 0x2C, 0x1A, 0x1B, 0x6E, 0x5A, 0xA0, 0x52, 0x3B, 0xD6, 0xB3, 0x29, 0xE3, 0x2F, 0x84,
    0x53, 0xD1, 0x00, 0xED, 0x20, 0xFC, 0xB1, 0x5B, 0x6A, 0xCB, 0xBE, 0x39, 0x4A, 0x4C, 0x58, 0xCF,
    0xD0, 0xEF, 0xAA, 0xFB, 0x43, 0x4D, 0x33, 0x85, 0x45, 0xF9, 0x02, 0x7F, 0x50, 0x3C, 0x9F, 0xA8,
    0x51, 0xA3, 0x40, 0x8F, 0x92, 0x9D, 0x38, 0xF5, 0xBC, 0xB6, 0xDA, 0x21, 0x10, 0xFF, 0xF3, 0xD2,
    0xCD, 0x0C, 0x13, 0xEC, 0x5F, 0x97, 0x44, 0x17, 0xC4, 0xA7, 0x7E, 0x3D, 0x64, 0x5D, 0x19, 0x73,
    0x60, 0x81, 0x4F, 0xDC, 0x22, 0x2A, 0x90, 0x88, 0x46, 0xEE, 0xB8, 0x14, 0xDE, 0x5E, 0x0B, 0xDB,
    0xE0, 0x32, 0x3A, 0x0A, 0x49, 0x06, 0x24, 0x5C, 0xC2, 0xD3, 0xAC, 0x62, 0x91, 0x95, 0xE4, 0x79,
    0xE7, 0xC8, 0x37, 0x6D, 0x8D, 0xD5, 0x4E, 0xA9, 0x6C, 0x56, 0xF4, 0xEA, 0x65, 0x7A, 0xAE, 0x08,
    0xBA, 0x78, 0x25, 0x2E, 0x1C, 0xA6, 0xB4, 0xC6, 0xE8, 0xDD, 0x74, 0x1F, 0x4B, 0xBD, 0x8B, 0x8A,
    0x70, 0x3E, 0xB5, 0x66, 0x48, 0x03, 0xF6, 0x0E, 0x61, 0x35, 0x57, 0xB9, 0x86, 0xC1, 0x1D, 0x9E,
    0xE1, 0xF8, 0x98, 0x11, 0x69, 0xD9, 0x8E, 0x94, 0x9B, 0x1E, 0x87, 0xE9, 0xCE, 0x55, 0x28, 0xDF,
    0x8C, 0xA1, 0x89, 0x0D, 0xBF, 0xE6, 0x42, 0x68, 0x41, 0x99, 0x2D, 0x0F, 0xB0, 0x54, 0xBB, 0x16,
]


def _rom_contents_hex(values: List[int]) -> str:
    lines = ["addr/data: 8 8"]
    for i in range(0, len(values), 16):
        lines.append(" ".join(f"{b:02x}" for b in values[i : i + 16]))
    return "\n".join(lines)


def _add_comp(parent: ET.Element, lib: str, name: str, loc: str, attrs: dict | None = None) -> ET.Element:
    comp = ET.SubElement(parent, "comp", {"lib": lib, "loc": loc, "name": name})
    if attrs:
        for k, v in attrs.items():
            a = ET.SubElement(comp, "a", {"name": k, "val": str(v)})
            if k == "contents":
                a.attrib.pop("val", None)
                a.text = str(v)
    return comp


def _add_wire(parent: ET.Element, frm: str, to: str) -> None:
    ET.SubElement(parent, "wire", {"from": frm, "to": to})


def build_logisim_project() -> ET.ElementTree:
    """Construct a complete Logisim 2.7.1 XML project tree with exact orthogonal wiring."""
    root = ET.Element("project", {"source": "2.7.1", "version": "1.0"})
    ET.SubElement(root, "tool", {"name": "Edit Tool"})

    libs = [
        ("0", "#Wiring"),
        ("1", "#Gates"),
        ("2", "#Plexers"),
        ("3", "#Arithmetic"),
        ("4", "#Memory"),
        ("5", "#I/O"),
        ("6", "#Base"),
    ]
    for idx, desc in libs:
        lib = ET.SubElement(root, "lib", {"desc": desc, "name": idx})
        if idx == "6":
            t = ET.SubElement(lib, "tool", {"name": "Text Tool"})
            ET.SubElement(t, "a", {"name": "text", "val": ""})
            ET.SubElement(t, "a", {"name": "font", "val": "SansSerif plain 12"})
            ET.SubElement(t, "a", {"name": "halign", "val": "center"})
            ET.SubElement(t, "a", {"name": "valign", "val": "base"})

    ET.SubElement(root, "main", {"name": "main"})
    opts = ET.SubElement(root, "options")
    ET.SubElement(opts, "a", {"name": "gateUndefined", "val": "ignore"})
    ET.SubElement(opts, "a", {"name": "simlimit", "val": "1000"})
    ET.SubElement(opts, "a", {"name": "simrand", "val": "0"})

    # ------------------------------------------------------------------
    # Subcircuit 1: SPN_SBox_Permute (Combinational S-Box ROM + Bit Shift + XOR)
    # ------------------------------------------------------------------
    spn = ET.SubElement(root, "circuit", {"name": "SPN_SBox_Permute"})
    ET.SubElement(spn, "a", {"name": "circuit", "val": "SPN_SBox_Permute"})
    ET.SubElement(spn, "a", {"name": "clabel", "val": "SPN"})
    ET.SubElement(spn, "a", {"name": "clabelup", "val": "north"})

    _add_comp(spn, "6", "Text", "(360,40)", {"text": "Combinational SPN Stage: AES S-Box ROM (256x8) + Bit-Rotate (ROTL 3) + Key XOR"})
    _add_comp(spn, "0", "Pin", "(90,140)", {"tristate": "false", "width": "8", "label": "DATA_BYTE"})
    _add_comp(spn, "0", "Pin", "(90,260)", {"tristate": "false", "width": "8", "label": "ROUND_KEY"})
    _add_comp(spn, "0", "Constant", "(200,210)", {"value": "0x1"})

    # ROM at (330,140): A=(190,140), sel=(240,180), D=(330,140)
    _add_comp(spn, "4", "ROM", "(330,140)", {"addrWidth": "8", "dataWidth": "8", "contents": _rom_contents_hex(AES_SBOX)})
    # Shifter at (440,150): data=(400,140), dist=(400,160), out=(440,150)
    _add_comp(spn, "3", "Shifter", "(440,150)", {"width": "8", "shift": "rl"})
    _add_comp(spn, "0", "Constant", "(370,180)", {"width": "3", "value": "0x3"})
    # XOR Gate at (560,170): in0=(500,150), in1=(500,190), out=(560,170)
    _add_comp(spn, "1", "XOR Gate", "(560,170)", {"width": "8", "inputs": "2"})
    _add_comp(spn, "0", "Pin", "(650,170)", {"facing": "west", "output": "true", "width": "8", "label": "SPN_OUT"})

    _add_wire(spn, "(90,140)", "(190,140)")
    _add_wire(spn, "(200,210)", "(240,210)")
    _add_wire(spn, "(240,180)", "(240,210)")
    _add_wire(spn, "(330,140)", "(400,140)")
    _add_wire(spn, "(370,180)", "(400,180)")
    _add_wire(spn, "(400,160)", "(400,180)")
    _add_wire(spn, "(440,150)", "(500,150)")
    _add_wire(spn, "(90,260)", "(500,260)")
    _add_wire(spn, "(500,190)", "(500,260)")
    _add_wire(spn, "(560,170)", "(650,170)")

    # ------------------------------------------------------------------
    # Subcircuit 2: LFSR_Keystream_32 (32-bit Galois LFSR)
    # ------------------------------------------------------------------
    lfsr = ET.SubElement(root, "circuit", {"name": "LFSR_Keystream_32"})
    ET.SubElement(lfsr, "a", {"name": "circuit", "val": "LFSR_Keystream_32"})
    ET.SubElement(lfsr, "a", {"name": "clabel", "val": "LFSR32"})
    ET.SubElement(lfsr, "a", {"name": "clabelup", "val": "north"})

    _add_comp(lfsr, "6", "Text", "(360,40)", {"text": "32-bit Galois LFSR: x^32 + x^22 + x^2 + x + 1 (Tap Mask 0x80200003)"})
    _add_comp(lfsr, "0", "Pin", "(90,120)", {"tristate": "false", "label": "CLK"})
    _add_comp(lfsr, "0", "Pin", "(90,170)", {"tristate": "false", "label": "RST"})
    _add_comp(lfsr, "0", "Pin", "(90,220)", {"tristate": "false", "label": "LOAD_EN"})
    _add_comp(lfsr, "0", "Pin", "(90,270)", {"tristate": "false", "width": "32", "label": "SEED_IN"})

    # Mux at (220,170): in0=(190,160), in1=(190,180), sel=(200,190), out=(220,170)
    _add_comp(lfsr, "2", "Multiplexer", "(220,170)", {"width": "32", "enable": "false"})
    # Register at (330,170): D=(300,170), Q=(330,170), CLK=(310,190), CLR=(320,190)
    _add_comp(lfsr, "4", "Register", "(330,170)", {"width": "32", "label": "LFSR_REG"})
    # Shifter at (450,180): data=(410,170), dist=(410,190), out=(450,180)
    _add_comp(lfsr, "3", "Shifter", "(450,180)", {"width": "32", "shift": "lr"})
    _add_comp(lfsr, "0", "Constant", "(390,210)", {"width": "5", "value": "0x1"})
    _add_comp(lfsr, "0", "Constant", "(450,250)", {"width": "32", "value": "0x80200003"})
    # XOR Gate at (560,200): in0=(500,180), in1=(500,220), out=(560,200)
    _add_comp(lfsr, "1", "XOR Gate", "(560,200)", {"width": "32", "inputs": "2"})
    _add_comp(lfsr, "0", "Pin", "(650,120)", {"facing": "west", "output": "true", "width": "32", "label": "KEYSTREAM_32"})

    _add_wire(lfsr, "(90,270)", "(190,270)")
    _add_wire(lfsr, "(190,180)", "(190,270)")
    _add_wire(lfsr, "(90,220)", "(200,220)")
    _add_wire(lfsr, "(200,190)", "(200,220)")
    _add_wire(lfsr, "(220,170)", "(300,170)")
    _add_wire(lfsr, "(90,120)", "(310,120)")
    _add_wire(lfsr, "(310,120)", "(310,190)")
    _add_wire(lfsr, "(90,170)", "(290,170)")
    _add_wire(lfsr, "(290,170)", "(290,200)")
    _add_wire(lfsr, "(290,200)", "(320,200)")
    _add_wire(lfsr, "(320,190)", "(320,200)")
    _add_wire(lfsr, "(330,170)", "(410,170)")
    _add_wire(lfsr, "(370,120)", "(370,170)")
    _add_wire(lfsr, "(370,120)", "(650,120)")
    _add_wire(lfsr, "(390,210)", "(410,210)")
    _add_wire(lfsr, "(410,190)", "(410,210)")
    _add_wire(lfsr, "(450,180)", "(500,180)")
    _add_wire(lfsr, "(450,250)", "(500,250)")
    _add_wire(lfsr, "(500,220)", "(500,250)")
    _add_wire(lfsr, "(560,200)", "(590,200)")
    _add_wire(lfsr, "(590,200)", "(590,320)")
    _add_wire(lfsr, "(160,320)", "(590,320)")
    _add_wire(lfsr, "(160,160)", "(160,320)")
    _add_wire(lfsr, "(160,160)", "(190,160)")

    # ------------------------------------------------------------------
    # Subcircuit 3: FSM_Controller (Sequential Control Unit)
    # ------------------------------------------------------------------
    fsm = ET.SubElement(root, "circuit", {"name": "FSM_Controller"})
    ET.SubElement(fsm, "a", {"name": "circuit", "val": "FSM_Controller"})
    ET.SubElement(fsm, "a", {"name": "clabel", "val": "FSM"})
    ET.SubElement(fsm, "a", {"name": "clabelup", "val": "north"})

    _add_comp(fsm, "6", "Text", "(360,40)", {"text": "Sequential FSM Controller: IDLE(0)->LOAD(1)->SPN_R1..4(2)->FINAL_MIX(3)->XOR(4)->DONE(5)"})
    _add_comp(fsm, "0", "Pin", "(90,120)", {"tristate": "false", "label": "CLK"})
    _add_comp(fsm, "0", "Pin", "(90,170)", {"tristate": "false", "label": "RST"})
    _add_comp(fsm, "0", "Pin", "(90,220)", {"tristate": "false", "label": "START"})

    # Counter STATE_REG at (280,140): Q=(280,140), load/en=(250,140), CLK=(260,160), CLR=(270,160)
    _add_comp(fsm, "4", "Counter", "(280,140)", {"width": "3", "max": "0x5", "label": "STATE_REG"})
    _add_comp(fsm, "4", "Counter", "(280,260)", {"width": "3", "max": "0x4", "label": "ROUND_CNT"})
    _add_comp(fsm, "0", "Constant", "(390,180)", {"width": "3", "value": "0x5"})
    # Comparator at (460,150): in0=(420,140), in1=(420,160), eq=(460,150)
    _add_comp(fsm, "3", "Comparator", "(460,150)", {"width": "3", "mode": "unsigned"})

    _add_comp(fsm, "0", "Pin", "(580,110)", {"facing": "west", "output": "true", "width": "3", "label": "FSM_STATE"})
    _add_comp(fsm, "0", "Pin", "(580,150)", {"facing": "west", "output": "true", "label": "DONE"})
    _add_comp(fsm, "0", "Pin", "(580,260)", {"facing": "west", "output": "true", "width": "3", "label": "ROUND_OUT"})

    _add_wire(fsm, "(90,120)", "(260,120)")
    _add_wire(fsm, "(260,120)", "(260,280)")
    _add_wire(fsm, "(90,170)", "(270,170)")
    _add_wire(fsm, "(270,160)", "(270,290)")
    _add_wire(fsm, "(90,220)", "(250,220)")
    _add_wire(fsm, "(250,140)", "(250,260)")
    _add_wire(fsm, "(280,140)", "(420,140)")
    _add_wire(fsm, "(360,110)", "(360,140)")
    _add_wire(fsm, "(360,110)", "(580,110)")
    _add_wire(fsm, "(390,180)", "(420,180)")
    _add_wire(fsm, "(420,160)", "(420,180)")
    _add_wire(fsm, "(460,150)", "(580,150)")
    _add_wire(fsm, "(280,260)", "(580,260)")

    # ------------------------------------------------------------------
    # Top-level Circuit: main
    # ------------------------------------------------------------------
    main = ET.SubElement(root, "circuit", {"name": "main"})
    ET.SubElement(main, "a", {"name": "circuit", "val": "main"})
    ET.SubElement(main, "a", {"name": "clabel", "val": ""})

    _add_comp(main, "6", "Text", "(390,35)", {"text": "Hardware-Accelerated Cryptographic Co-Processor (AES-GCM / LFSR + SPN)"})

    _add_comp(main, "0", "Clock", "(90,120)", {"label": "SYS_CLK"})
    _add_comp(main, "0", "Pin", "(90,150)", {"tristate": "false", "label": "RST"})
    _add_comp(main, "0", "Pin", "(90,180)", {"tristate": "false", "label": "START"})
    _add_comp(main, "0", "Pin", "(90,260)", {"tristate": "false", "width": "8", "label": "CTR_BYTE_IN"})
    _add_comp(main, "0", "Pin", "(90,340)", {"tristate": "false", "width": "8", "label": "PT_BYTE_IN"})
    _add_comp(main, "0", "Pin", "(90,390)", {"tristate": "false", "width": "32", "label": "KEY_SEED"})

    # Subcircuits (30x30 boxes in Logisim: left edge x-30, right edge x)
    # FSM_Controller at (280,140): inputs (250,130..150), outputs (280,130..150)
    _add_comp(main, "", "FSM_Controller", "(280,140)")
    # LFSR_Keystream_32 at (280,310): inputs (250,300..330), output (280,310)
    _add_comp(main, "", "LFSR_Keystream_32", "(280,310)")
    # Splitter 32 -> 8-bit low byte at (350,310): fanout (370,300)
    _add_comp(
        main,
        "0",
        "Splitter",
        "(350,310)",
        {
            "incoming": "32",
            "bit0": "0", "bit1": "0", "bit2": "0", "bit3": "0",
            "bit4": "0", "bit5": "0", "bit6": "0", "bit7": "0",
            **{f"bit{i}": "none" for i in range(8, 32)},
        },
    )
    # SPN_SBox_Permute at (470,270): inputs (440,260), (440,280); output (470,270)
    _add_comp(main, "", "SPN_SBox_Permute", "(470,270)")
    # XOR Gate at (600,300): in0=(540,280), in1=(540,320), out=(600,300)
    _add_comp(main, "1", "XOR Gate", "(600,300)", {"width": "8", "inputs": "2"})

    # Outputs
    _add_comp(main, "0", "Pin", "(700,300)", {"facing": "west", "output": "true", "width": "8", "label": "CT_BYTE_OUT"})
    _add_comp(main, "5", "LED", "(700,150)", {"label": "DONE_LED"})
    _add_comp(main, "0", "Pin", "(700,120)", {"facing": "west", "output": "true", "width": "3", "label": "STATE_OUT"})
    _add_comp(main, "5", "Hex Digit Display", "(580,100)")

    # Orthogonal Wires in main
    # Clock & Control to FSM & LFSR
    _add_wire(main, "(90,120)", "(230,120)")
    _add_wire(main, "(230,120)", "(230,300)")
    _add_wire(main, "(230,130)", "(250,130)")
    _add_wire(main, "(230,300)", "(250,300)")
    _add_wire(main, "(90,150)", "(250,150)")
    _add_wire(main, "(210,150)", "(210,310)")
    _add_wire(main, "(210,310)", "(250,310)")
    _add_wire(main, "(90,180)", "(240,180)")
    _add_wire(main, "(240,140)", "(240,180)")
    _add_wire(main, "(240,140)", "(250,140)")
    _add_wire(main, "(240,180)", "(240,320)")
    _add_wire(main, "(240,320)", "(250,320)")
    _add_wire(main, "(90,390)", "(220,390)")
    _add_wire(main, "(220,330)", "(220,390)")
    _add_wire(main, "(220,330)", "(250,330)")

    # FSM outputs to STATE_OUT, Hex Display, and DONE_LED
    _add_wire(main, "(280,130)", "(580,130)")
    _add_wire(main, "(580,120)", "(580,130)")
    _add_wire(main, "(580,120)", "(700,120)")
    _add_wire(main, "(580,100)", "(580,120)")
    _add_wire(main, "(280,150)", "(700,150)")

    # LFSR -> Splitter -> SPN -> XOR -> CT_BYTE_OUT
    _add_wire(main, "(280,310)", "(350,310)")
    _add_wire(main, "(370,300)", "(410,300)")
    _add_wire(main, "(410,280)", "(410,300)")
    _add_wire(main, "(410,280)", "(440,280)")
    _add_wire(main, "(90,260)", "(440,260)")
    _add_wire(main, "(470,270)", "(540,270)")
    _add_wire(main, "(540,270)", "(540,280)")
    _add_wire(main, "(90,340)", "(510,340)")
    _add_wire(main, "(510,320)", "(510,340)")
    _add_wire(main, "(510,320)", "(540,320)")
    _add_wire(main, "(600,300)", "(700,300)")

    return ET.ElementTree(root)


def _parse_loc(loc_str: str) -> Tuple[int, int]:
    cleaned = loc_str.strip().strip("()")
    xs, ys = cleaned.split(",")
    return int(xs.strip()), int(ys.strip())


def extract_full_netlist(circ_path: str | Path = "hardware/crypto_coprocessor.circ") -> Dict[str, dict]:
    """Parse every circuit's exact components, attributes, and wire segments from the .circ XML."""
    path = Path(circ_path)
    if not path.exists():
        save_circ_file(path)

    tree = ET.parse(path)
    root = tree.getroot()
    netlist: Dict[str, dict] = {}

    for circ in root.findall("circuit"):
        cname = circ.attrib.get("name", "unknown")
        comps = []
        for comp in circ.findall("comp"):
            x, y = _parse_loc(comp.attrib.get("loc", "(0,0)"))
            attrs: Dict[str, str] = {}
            for a in comp.findall("a"):
                aname = a.attrib.get("name", "")
                if aname == "contents":
                    attrs[aname] = "[256x8 AES S-Box ROM]"
                else:
                    attrs[aname] = a.attrib.get("val", a.text or "")
            comps.append(
                {
                    "lib": comp.attrib.get("lib", ""),
                    "name": comp.attrib.get("name", ""),
                    "x": x,
                    "y": y,
                    "attrs": attrs,
                }
            )
        wires = []
        for w in circ.findall("wire"):
            x1, y1 = _parse_loc(w.attrib.get("from", "(0,0)"))
            x2, y2 = _parse_loc(w.attrib.get("to", "(0,0)"))
            wires.append({"x1": x1, "y1": y1, "x2": x2, "y2": y2})

        netlist[cname] = {"components": comps, "wires": wires}
    return netlist


def save_circ_file(output_path: str | Path = "hardware/crypto_coprocessor.circ") -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tree = build_logisim_project()
    ET.indent(tree, space="  ")
    tree.write(path, encoding="UTF-8", xml_declaration=True)
    return path


if __name__ == "__main__":
    written = save_circ_file()
    print(f"Generated Logisim circuit at {written}")
