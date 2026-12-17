"""Build a round-iterative AES-128 encryption datapath for Logisim Evolution."""
from scripts.build_circuits import Sheet, rom

# FIPS 197, Table 4. The table is read by ROMs during simulation.
SBOX = bytes.fromhex("""
63 7c 77 7b f2 6b 6f c5 30 01 67 2b fe d7 ab 76
ca 82 c9 7d fa 59 47 f0 ad d4 a2 af 9c a4 72 c0
b7 fd 93 26 36 3f f7 cc 34 a5 e5 f1 71 d8 31 15
04 c7 23 c3 18 96 05 9a 07 12 80 e2 eb 27 b2 75
09 83 2c 1a 1b 6e 5a a0 52 3b d6 b3 29 e3 2f 84
53 d1 00 ed 20 fc b1 5b 6a cb be 39 4a 4c 58 cf
d0 ef aa fb 43 4d 33 85 45 f9 02 7f 50 3c 9f a8
51 a3 40 8f 92 9d 38 f5 bc b6 da 21 10 ff f3 d2
cd 0c 13 ec 5f 97 44 17 c4 a7 7e 3d 64 5d 19 73
60 81 4f dc 22 2a 90 88 46 ee b8 14 de 5e 0b db
e0 32 3a 0a 49 06 24 5c c2 d3 ac 62 91 95 e4 79
e7 c8 37 6d 8d d5 4e a9 6c 56 f4 ea 65 7a ae 08
ba 78 25 2e 1c a6 b4 c6 e8 dd 74 1f 4b bd 8b 8a
70 3e b5 66 48 03 f6 0e 61 35 57 b9 86 c1 1d 9e
e1 f8 98 11 69 d9 8e 94 9b 1e 87 e9 ce 55 28 df
8c a1 89 0d bf e6 42 68 41 99 2d 0f b0 54 bb 16
""")
DOUBLE = bytes(((v << 1) & 255) ^ (0x1b if v & 128 else 0) for v in range(256))


def aes(s=None):
    standalone = s is None
    if standalone:
        s = Sheet()
        s.controller(10)
        s.gate("OR", "LOAD", "BUSY", "WRITE")
    s.const("RCINIT", 1, 8)
    rom(s, "RC", "RCDOUBLE", DOUBLE)
    s.mux("RCDOUBLE", "RCINIT", "LOAD", "RCD")
    s.reg("RCD", "RC", "WRITE", 8)
    for row in range(4):
        rom(s, f"K{12 + (row + 1) % 4}", f"KS{row}", SBOX)
    s.gate("XOR", "KS0", "RC", "KSRC", 8)
    for i in range(16):
        if standalone or i:
            s.const(f"KEY{i}", i, 8)
            s.const(f"DATA{i}", 17 * i, 8)
        term = ("KSRC" if i == 0 else f"KS{i}") if i < 4 else f"NK{i - 4}"
        s.gate("XOR", f"K{i}", term, f"NK{i}", 8)
        s.mux(f"NK{i}", f"KEY{i}", "LOAD", f"KD{i}")
        s.reg(f"KD{i}", f"K{i}", "WRITE", 8)
        s.gate("XOR", f"DATA{i}", f"KEY{i}", f"WHITE{i}", 8)
        rom(s, f"Q{i}", f"SB{i}", SBOX)
    for c in range(4):
        # Column-major AES state. ShiftRows is realized by the net selection.
        row = [f"SB{4 * ((c + r) % 4) + r}" for r in range(4)]
        for r in range(4):
            i = c * 4 + r
            s.gate("XOR", row[r], row[(r + 1) % 4], f"PAIR{i}", 8)
        s.gate("XOR", f"PAIR{4*c}", f"PAIR{4*c+2}", f"TOTAL{c}", 8)
        for r in range(4):
            i = c * 4 + r
            rom(s, f"PAIR{i}", f"TWICE{i}", DOUBLE)
            s.gate("XOR", row[r], f"TOTAL{c}", f"BASE{i}", 8)
            s.gate("XOR", f"BASE{i}", f"TWICE{i}", f"MC{i}", 8)
            s.mux(f"MC{i}", row[r], "T9", f"ROUND{i}")
            s.gate("XOR", f"ROUND{i}", f"NK{i}", f"NEXT{i}", 8)
            s.mux(f"NEXT{i}", f"WHITE{i}", "LOAD", f"QD{i}")
            s.reg(f"QD{i}", f"Q{i}", "WRITE", 8)
    if not standalone:
        return
    for i in range(16):
        s.pin(f"Q{i}", f"out{i:02}", 8)
    s.status()
    s.save("aes128.circ")


if __name__ == "__main__":
    aes()
