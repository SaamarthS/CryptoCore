"""Run the Verilog design with Icarus and optionally compare live Logisim pins."""
import os
from pathlib import Path
import random
import shutil
import subprocess
import tempfile
import unittest

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from crypto.reference import spn, stream

FPGA = Path(__file__).resolve().parents[1] / "hardware" / "fpga"
DEFAULTS = [(0, 0x52, 0xA6, 0), (1, 0, 0, 0),
            (2, 0x00112233445566778899AABBCCDDEEFF, 0x000102030405060708090A0B0C0D0E0F, 0)]


def simulate(vectors):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        (work / "vectors.hex").write_text(
            "".join(f"{m:x} {p:x} {k:x} {f:x}\n" for m,p,k,f in vectors), encoding="ascii")
        subprocess.run(["iverilog", "-g2005", "-Irtl", "-s", "panel_tb", "-o",
                        str(work / "panel.vvp"), "rtl/cryptocore.v", "rtl/byte_rounds.v",
                        "rtl/aes_round.v", "tb/panel_tb.v"], cwd=FPGA, check=True, timeout=30)
        result = subprocess.run(["vvp", "panel.vvp"], cwd=work, check=True,
                                capture_output=True, text=True, timeout=90)
        rows = []
        for line in result.stdout.splitlines():
            if "$finish" in line:
                continue
            *words, flags = line.split()
            rows.append((*[int(x, 16) for x in words], flags))
        if len(rows) != 24 * len(vectors):
            raise AssertionError("Incomplete Verilog capture")
        return [rows[i:i+24] for i in range(0, len(rows), 24)]


@unittest.skipUnless(shutil.which("iverilog") and shutil.which("vvp"), "requires Icarus Verilog")
class RTLTests(unittest.TestCase):
    def test_round_trips(self):
        rng = random.Random(197)
        vectors = DEFAULTS + [(2, 0, 0, 0)]
        for mode in range(3):
            width = 128 if mode == 2 else 8
            for _ in range(32):
                vectors.append((mode, rng.getrandbits(width), rng.randrange(mode == 0, 1 << width), 0))
        vectors += [(m,p,k,1) for m,p,k,_ in vectors]
        for (mode, plain, key, flip), rows in zip(vectors, simulate(vectors)):
            if mode == 2:
                aes = Cipher(algorithms.AES(key.to_bytes(16, "big")), modes.ECB())
                enc = aes.encryptor().update(plain.to_bytes(16, "big"))
                cipher = int.from_bytes(enc, "big")
                damaged = bytes([enc[0] ^ flip]) + enc[1:]
                back = int.from_bytes(aes.decryptor().update(damaged), "big")
            elif mode == 1:
                cipher = spn(bytes([plain]), key)[0]
                back = spn(bytes([cipher ^ flip]), key, True)[0]
            else:
                cipher = stream(bytes([plain]), key)[0][0]
                back = stream(bytes([cipher ^ flip]), key)[0][0]
            n = (18, 6, 22)[mode]
            with self.subTest(mode=mode, plain=plain, key=key, flip=flip):
                self.assertTrue(all(row[-1][2] == "0" for row in rows[:n-1]))
                for state, ct, recovered, _, phase, flags in rows[n-1:]:
                    self.assertEqual((state,ct,recovered,phase,flags),
                                     (back,cipher,back,0,"001010" if flip else "001100"))

    def test_rejected_inputs(self):
        zero, idle = simulate([(0, 0x52, 0, 0), (3, 1, 1, 0)])
        self.assertEqual(zero, [(0,0,0,0,0,"000001")] * 24)
        self.assertEqual(idle, [(0,0,0,0,0,"000000")] * 24)

    @unittest.skipUnless(os.getenv("CRYPTOCORE_SIM_TESTS") == "1", "requires Logisim")
    def test_logisim_edges(self):
        from test_console import block, outputs, run_console
        for m, rows in enumerate(simulate(DEFAULTS)):
            panel = run_console(START=1, MODE=m)
            for edge, (rtl, pins) in enumerate(zip(rows, panel), 1):
                state, ct, back, seed, phase, flags = rtl
                values = outputs(pins, m)
                with self.subTest(mode=m, edge=edge):
                    self.assertEqual(flags, "".join(map(str, values[3:] + [pins[24]])))
                    self.assertEqual(phase, sum(v << i for i,v in enumerate(pins[27:37])))
                    if m == 2:
                        self.assertEqual(state.to_bytes(16, "big"), block(pins, 1 if edge <= 11 else 2))
                    else:
                        self.assertEqual((ct,back), tuple(values[1:3]))
                    if m == 0:
                        self.assertEqual((state,seed), tuple(pins[25:27]))
