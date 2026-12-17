"""Attach passive probes to a disposable copy of an editable Logisim project."""
import xml.etree.ElementTree as ET
from integration.logisim import CIRCUITS, constant, run
from scripts.build_circuits import Sheet

STEPS = {"serial_lab": 8, "lfsr_reset_test": 8, "spn": 2, "spn_inverse": 2, "aes128": 10}


def capture(name: str, data: bytes, key: bytes) -> list[dict[str, int]]:
    steps = STEPS[name]
    width = 16 if name == "aes128" else 1
    if len(data) != width or len(key) != width:
        raise ValueError(f"Enter exactly {width * 2} hex digits per input")
    sheet = ET.parse(CIRCUITS / f"{name}.circ")
    ram = None
    signals = ["CLK", "START", "RESET", "LOAD", "BUSY", "DONE"]
    signals += [f"T{i}" for i in range(steps)]
    if name == "aes128":
        for i in range(16):
            constant(sheet, f"DATA{i}", data[i])
            constant(sheet, f"KEY{i}", key[i])
        buses = [f"{prefix}{i}" for prefix in ("Q", "K", "SB", "MC", "NK", "NEXT") for i in range(16)]
        buses.append("RC")
    elif name.startswith("spn"):
        ram = data
        constant(sheet, "KEY", key[0])
        buses = "READADDR DATA K0 K1 K2 INPUT WHITE SUB1 ROUND1 MID SUB2 LASTROUND BYTE".split()
        buses.append("PERM" if name == "spn" else "MIX1")
    else:
        if not key[0]:
            raise ValueError("Use a nonzero seed. Zero locks the feedback register.")
        constant(sheet, "DATA", data[0])
        constant(sheet, "SEED", key[0])
        signals += ["WRITE", "FEEDBACK", "MIXED", "Q0", "Q2", "Q3", "Q4", "D0"]
        buses = ["STATE", "BYTE"]
    probes = Sheet()
    probes.c = sheet.find("circuit")
    for pin in probes.c.findall("comp[@name='Pin']"):
        probes.c.remove(pin)
    # Place all probes below existing components in CLI readout order.
    bottom = max(int(c.get("loc").split(",")[1][:-1]) for c in probes.c.findall("comp"))
    probes.cells = 4 * (bottom // 170 + 2)
    for net in signals + buses:
        probes.pin(net, "probe_" + net, 1 if net in signals else 8)
    probes.pin("STOP" if ram else "DONE", "halt")
    lines = run(sheet, "table,halt", ram).splitlines()
    widths = [1] * len(signals) + [8] * len(buses)
    rows = []
    for line in lines:
        fields = line.replace(" ", "").split("\t")
        if [len(x) for x in fields] != widths or any(set(x) - {"0", "1"} for x in fields):
            raise RuntimeError("Undefined or missing probe values in Logisim")
        sample = dict(zip(signals + buses, (int(x, 2) for x in fields)))
        if sample["CLK"] != len(rows) % 2 or sum(sample[f"T{i}"] for i in range(steps)) != sample["BUSY"]:
            raise RuntimeError("Invalid clock or one-hot phase trace")
        rows.append(sample)
    if not rows or not rows[-1]["DONE"] or not rows[-1]["CLK"]:
        raise RuntimeError("Incomplete simulator trace")
    return rows
