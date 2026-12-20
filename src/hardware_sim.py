"""
Cycle-Accurate Hardware Co-Processor Simulator & Logisim (.circ) Bridge.

Parses `hardware/crypto_coprocessor.circ` directly to load the ROM S-Box,
LFSR feedback polynomial mask, bit-shift parameters, and netlist metadata,
then executes the sequential Finite State Machine (FSM) and combinational
SPN + Galois LFSR hardware pipeline cycle-by-cycle.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from src.circ_generator import AES_SBOX, save_circ_file


class FSMState(IntEnum):
    IDLE = 0
    LOAD = 1
    SPN_ROUND = 2
    FINAL_MIX = 3
    XOR_PAYLOAD = 4
    DONE = 5


FSM_STATE_NAMES: Dict[int, str] = {
    FSMState.IDLE: "IDLE",
    FSMState.LOAD: "LOAD",
    FSMState.SPN_ROUND: "SPN_ROUND",
    FSMState.FINAL_MIX: "FINAL_MIX",
    FSMState.XOR_PAYLOAD: "XOR_PAYLOAD",
    FSMState.DONE: "DONE",
}

# AES-style ShiftRows byte permutation over a 4x4 state matrix (column-major 16 bytes)
SHIFT_ROWS_PERM: Tuple[int, ...] = (0, 5, 10, 15, 4, 9, 14, 3, 8, 13, 2, 7, 12, 1, 6, 11)


@dataclass
class CircMetadata:
    """Extracted hardware netlist metadata from Logisim .circ XML."""

    circ_path: str
    circuits: List[str]
    component_counts: Dict[str, int]
    wire_counts: Dict[str, int]
    sbox_rom: List[int]
    lfsr_tap_mask: int
    bit_rotate_left: int


@dataclass
class CycleSnapshot:
    """Signal & register snapshot at a single rising clock edge."""

    cycle: int
    fsm_state_code: int
    fsm_state: str
    round_num: int
    lfsr_lanes_hex: List[str]
    round_key_hex: str
    spn_state_hex: str
    sbox_samples: List[Dict[str, str]]
    bit_shift_desc: str
    keystream_hex: str
    data_out_hex: str
    done: bool

    def to_dict(self) -> Dict[str, object]:
        return {
            "cycle": self.cycle,
            "fsm_state_code": self.fsm_state_code,
            "fsm_state": self.fsm_state,
            "fsm_state_bin": f"{self.fsm_state_code:03b}",
            "round_num": self.round_num,
            "lfsr_lanes_hex": self.lfsr_lanes_hex,
            "round_key_hex": self.round_key_hex,
            "spn_state_hex": self.spn_state_hex,
            "sbox_samples": self.sbox_samples,
            "bit_shift_desc": self.bit_shift_desc,
            "keystream_hex": self.keystream_hex,
            "data_out_hex": self.data_out_hex,
            "done": self.done,
        }


def load_circ_metadata(circ_path: str | Path = "hardware/crypto_coprocessor.circ") -> CircMetadata:
    """Parse Logisim XML circuit file and extract ROM S-Box, LFSR taps, and component stats."""
    path = Path(circ_path)
    if not path.exists():
        save_circ_file(path)

    tree = ET.parse(path)
    root = tree.getroot()

    circuits: List[str] = []
    component_counts: Dict[str, int] = {}
    wire_counts: Dict[str, int] = {}
    sbox_rom: List[int] = list(AES_SBOX)
    lfsr_tap_mask = 0x80200003
    bit_rotate_left = 3

    for circ in root.findall("circuit"):
        cname = circ.attrib.get("name", "unknown")
        circuits.append(cname)
        comps = circ.findall("comp")
        wires = circ.findall("wire")
        component_counts[cname] = len(comps)
        wire_counts[cname] = len(wires)

        for comp in comps:
            comp_name = comp.attrib.get("name", "")
            if cname == "SPN_SBox_Permute" and comp_name == "ROM":
                for attr in comp.findall("a"):
                    if attr.attrib.get("name") == "contents" and attr.text:
                        parsed: List[int] = []
                        for line in attr.text.strip().splitlines():
                            if line.startswith("addr/data"):
                                continue
                            for tok in line.strip().split():
                                parsed.append(int(tok, 16))
                        if len(parsed) == 256:
                            sbox_rom = parsed
            elif cname == "LFSR_Keystream_32" and comp_name == "Constant":
                for attr in comp.findall("a"):
                    if attr.attrib.get("name") == "value":
                        val_str = attr.attrib.get("val", "")
                        if val_str.lower().startswith("0x802"):
                            lfsr_tap_mask = int(val_str, 16)
            elif cname == "SPN_SBox_Permute" and comp_name == "Constant":
                width_attr = next(
                    (a.attrib.get("val") for a in comp.findall("a") if a.attrib.get("name") == "width"),
                    None,
                )
                val_attr = next(
                    (a.attrib.get("val") for a in comp.findall("a") if a.attrib.get("name") == "value"),
                    None,
                )
                if width_attr == "3" and val_attr:
                    bit_rotate_left = int(val_attr, 16)

    return CircMetadata(
        circ_path=str(path),
        circuits=circuits,
        component_counts=component_counts,
        wire_counts=wire_counts,
        sbox_rom=sbox_rom,
        lfsr_tap_mask=lfsr_tap_mask,
        bit_rotate_left=bit_rotate_left,
    )


def _rotl8(val: int, bits: int) -> int:
    bits &= 7
    return ((val << bits) | (val >> (8 - bits))) & 0xFF


def _galois_lfsr32_step(state: int, tap_mask: int) -> int:
    """One clock tick of a 32-bit Galois LFSR (x^32 + x^22 + x^2 + x + 1)."""
    if state == 0:
        state = 0xACE1BEEF  # Hardware non-zero lockup guard
    lsb = state & 1
    state >>= 1
    if lsb:
        state ^= tap_mask
    return state & 0xFFFFFFFF


@dataclass
class CryptoCoProcessor:
    """
    Simulated Logisim Hardware Co-Processor executing 128-bit CTR/SPN+LFSR blocks.

    Each 16-byte block executes deterministically in 8 hardware clock cycles:
      Cycle 1: IDLE -> LOAD (latch Key, Counter/Nonce block, Payload, seed 4x32-bit LFSRs)
      Cycles 2..5: SPN_ROUND 1..4 (16x ROM S-Box + ShiftRows + Bit-RotL + LFSR RK XOR)
      Cycle 6: FINAL_MIX (final S-Box + ShiftRows + whitened LFSR keystream latch)
      Cycle 7: XOR_PAYLOAD (128-bit hardware XOR: Keystream ^ Payload)
      Cycle 8: DONE (assert DONE=1, output valid 16-byte block)
    """

    metadata: CircMetadata = field(default_factory=load_circ_metadata)
    total_rounds: int = 4

    # Internal hardware registers
    state: FSMState = FSMState.IDLE
    cycle: int = 0
    round_cnt: int = 0
    lfsr_lanes: List[int] = field(default_factory=lambda: [0, 0, 0, 0])
    spn_state: bytearray = field(default_factory=lambda: bytearray(16))
    payload_reg: bytes = b"\x00" * 16
    key_reg: bytes = b"\x00" * 16
    keystream_reg: bytes = b"\x00" * 16
    data_out_reg: bytes = b"\x00" * 16
    last_round_key: bytes = b"\x00" * 16
    last_sbox_samples: List[Dict[str, str]] = field(default_factory=list)
    last_shift_desc: str = "NOP"
    done: bool = False
    _sbox_rotl: Tuple[int, ...] = field(init=False, repr=False)
    _rotl1_tbl: Tuple[int, ...] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        rot = self.metadata.bit_rotate_left & 7
        self._sbox_rotl = tuple(_rotl8(b, rot) for b in self.metadata.sbox_rom)
        self._rotl1_tbl = tuple(_rotl8(i, 1) for i in range(256))

    def reset(self) -> None:
        self.state = FSMState.IDLE
        self.cycle = 0
        self.round_cnt = 0
        self.lfsr_lanes = [0, 0, 0, 0]
        self.spn_state = bytearray(16)
        self.payload_reg = b"\x00" * 16
        self.key_reg = b"\x00" * 16
        self.keystream_reg = b"\x00" * 16
        self.data_out_reg = b"\x00" * 16
        self.last_round_key = b"\x00" * 16
        self.last_sbox_samples = []
        self.last_shift_desc = "RST=1 -> Registers cleared"
        self.done = False

    def load_inputs(self, key: bytes, counter_block: bytes, payload_block: bytes) -> None:
        if len(key) != 16 or len(counter_block) != 16 or len(payload_block) != 16:
            raise ValueError("Hardware bus expects exact 16-byte (128-bit) key, counter, and payload blocks.")
        self.reset()
        self.key_reg = key
        self.spn_state = bytearray(counter_block)
        self.payload_reg = payload_block

    def _lfsr_bytes(self) -> bytes:
        return b"".join(lane.to_bytes(4, "big") for lane in self.lfsr_lanes)

    def _advance_lfsr_bank(self) -> bytes:
        mask = self.metadata.lfsr_tap_mask
        # Cross-couple neighboring lanes by 1 bit per tick for full 128-bit diffusion
        new_lanes = []
        for idx in range(4):
            coupled = self.lfsr_lanes[idx] ^ ((self.lfsr_lanes[(idx + 1) % 4] & 0xFFFF) << 16)
            new_lanes.append(_galois_lfsr32_step(coupled, mask))
        self.lfsr_lanes = new_lanes
        return self._lfsr_bytes()

    def _apply_spn_layer(self, round_key: bytes, final_only: bool = False) -> None:
        sbox = self.metadata.sbox_rom
        rot = self.metadata.bit_rotate_left

        # 1. Parallel 16x ROM S-Box substitution
        samples: List[Dict[str, str]] = []
        sub_bytes = bytearray(16)
        for i in range(16):
            inp = self.spn_state[i]
            out = sbox[inp]
            sub_bytes[i] = out
            if i < 4:
                samples.append({"lane": f"B{i}", "in": f"0x{inp:02X}", "out": f"0x{out:02X}"})
        self.last_sbox_samples = samples

        # 2. Combinational ShiftRows + Bit-Rotate Left by `rot` bits
        permuted = bytearray(16)
        for dst_idx, src_idx in enumerate(SHIFT_ROWS_PERM):
            permuted[dst_idx] = _rotl8(sub_bytes[src_idx], rot)

        # 3. Mix neighboring bytes across 32-bit words (hardware XOR tree)
        if not final_only:
            mixed = bytearray(16)
            for w in range(4):
                o = w * 4
                b0, b1, b2, b3 = permuted[o], permuted[o + 1], permuted[o + 2], permuted[o + 3]
                mixed[o] = b0 ^ b1 ^ _rotl8(b2, 1)
                mixed[o + 1] = b1 ^ b2 ^ _rotl8(b3, 1)
                mixed[o + 2] = b2 ^ b3 ^ _rotl8(b0, 1)
                mixed[o + 3] = b3 ^ b0 ^ _rotl8(b1, 1)
            permuted = mixed

        # 4. AddRoundKey (128-bit XOR gate bank)
        for i in range(16):
            permuted[i] ^= round_key[i]

        self.spn_state = permuted
        self.last_round_key = round_key
        self.last_shift_desc = f"ShiftRows + ROTL({rot}) + XOR_RK"

    def step_clock(self) -> CycleSnapshot:
        """Advance hardware FSM by exactly one rising clock edge."""
        self.cycle += 1

        if self.state == FSMState.IDLE:
            # Transition to LOAD and seed LFSR lanes from Key ^ CounterBlock
            self.state = FSMState.LOAD
            self.round_cnt = 0
            seed_bytes = bytes(k ^ c for k, c in zip(self.key_reg, self.spn_state))
            self.lfsr_lanes = [
                int.from_bytes(seed_bytes[i * 4 : (i + 1) * 4], "big") or (0x9E3779B9 ^ (i + 1))
                for i in range(4)
            ]
            # Initial key whitening on input counter block
            self.spn_state = bytearray(c ^ k for c, k in zip(self.spn_state, self.key_reg))
            self.last_round_key = self.key_reg
            self.last_sbox_samples = []
            self.last_shift_desc = "LATCH KEY ^ CTR_BLK -> Seed 4x32-bit LFSR"

        elif self.state == FSMState.LOAD:
            self.state = FSMState.SPN_ROUND
            self.round_cnt = 1
            rk = self._advance_lfsr_bank()
            self._apply_spn_layer(rk, final_only=False)

        elif self.state == FSMState.SPN_ROUND:
            if self.round_cnt < self.total_rounds:
                self.round_cnt += 1
                rk = self._advance_lfsr_bank()
                self._apply_spn_layer(rk, final_only=False)
            else:
                self.state = FSMState.FINAL_MIX
                rk = self._advance_lfsr_bank()
                self._apply_spn_layer(rk, final_only=True)
                self.keystream_reg = bytes(self.spn_state)

        elif self.state == FSMState.FINAL_MIX:
            self.state = FSMState.XOR_PAYLOAD
            self.data_out_reg = bytes(p ^ k for p, k in zip(self.payload_reg, self.keystream_reg))
            self.last_sbox_samples = []
            self.last_shift_desc = "128-bit XOR Array: PAYLOAD ^ KEYSTREAM"

        elif self.state == FSMState.XOR_PAYLOAD:
            self.state = FSMState.DONE
            self.done = True
            self.last_shift_desc = "DONE=1: Output Bus Latched"

        elif self.state == FSMState.DONE:
            pass

        return self.snapshot()

    def snapshot(self) -> CycleSnapshot:
        return CycleSnapshot(
            cycle=self.cycle,
            fsm_state_code=int(self.state),
            fsm_state=FSM_STATE_NAMES[int(self.state)],
            round_num=self.round_cnt,
            lfsr_lanes_hex=[f"{lane:08X}" for lane in self.lfsr_lanes],
            round_key_hex=self.last_round_key.hex().upper(),
            spn_state_hex=bytes(self.spn_state).hex().upper(),
            sbox_samples=list(self.last_sbox_samples),
            bit_shift_desc=self.last_shift_desc,
            keystream_hex=self.keystream_reg.hex().upper(),
            data_out_hex=self.data_out_reg.hex().upper(),
            done=self.done,
        )

    def _run_block_fast(self, key: bytes, counter_block: bytes, payload_block: bytes) -> Tuple[bytes, bytes]:
        """Exact fast-path equivalent of 8 FSM clock cycles when trace capture is off."""
        mask = self.metadata.lfsr_tap_mask
        sbox_rotl = self._sbox_rotl
        rotl1 = self._rotl1_tbl

        k_int = int.from_bytes(key, "big")
        c_int = int.from_bytes(counter_block, "big")
        p_int = int.from_bytes(payload_block, "big")

        seed_int = k_int ^ c_int
        state_bytes = list(seed_int.to_bytes(16, "big"))
        l0 = ((seed_int >> 96) & 0xFFFFFFFF) or (0x9E3779B9 ^ 1)
        l1 = ((seed_int >> 64) & 0xFFFFFFFF) or (0x9E3779B9 ^ 2)
        l2 = ((seed_int >> 32) & 0xFFFFFFFF) or (0x9E3779B9 ^ 3)
        l3 = (seed_int & 0xFFFFFFFF) or (0x9E3779B9 ^ 4)

        for r in range(self.total_rounds + 1):
            # Advance 4x 32-bit Galois LFSR lanes
            c0 = l0 ^ ((l1 & 0xFFFF) << 16)
            c1 = l1 ^ ((l2 & 0xFFFF) << 16)
            c2 = l2 ^ ((l3 & 0xFFFF) << 16)
            c3 = l3 ^ ((l0 & 0xFFFF) << 16)
            l0 = _galois_lfsr32_step(c0, mask)
            l1 = _galois_lfsr32_step(c1, mask)
            l2 = _galois_lfsr32_step(c2, mask)
            l3 = _galois_lfsr32_step(c3, mask)
            rk_int = (l0 << 96) | (l1 << 64) | (l2 << 32) | l3

            # Fused S-Box + ShiftRows + ROTL(rot)
            p0 = sbox_rotl[state_bytes[0]]
            p1 = sbox_rotl[state_bytes[5]]
            p2 = sbox_rotl[state_bytes[10]]
            p3 = sbox_rotl[state_bytes[15]]
            p4 = sbox_rotl[state_bytes[4]]
            p5 = sbox_rotl[state_bytes[9]]
            p6 = sbox_rotl[state_bytes[14]]
            p7 = sbox_rotl[state_bytes[3]]
            p8 = sbox_rotl[state_bytes[8]]
            p9 = sbox_rotl[state_bytes[13]]
            p10 = sbox_rotl[state_bytes[2]]
            p11 = sbox_rotl[state_bytes[7]]
            p12 = sbox_rotl[state_bytes[12]]
            p13 = sbox_rotl[state_bytes[1]]
            p14 = sbox_rotl[state_bytes[6]]
            p15 = sbox_rotl[state_bytes[11]]

            if r < self.total_rounds:
                state_bytes = [
                    p0 ^ p1 ^ rotl1[p2], p1 ^ p2 ^ rotl1[p3], p2 ^ p3 ^ rotl1[p0], p3 ^ p0 ^ rotl1[p1],
                    p4 ^ p5 ^ rotl1[p6], p5 ^ p6 ^ rotl1[p7], p6 ^ p7 ^ rotl1[p4], p7 ^ p4 ^ rotl1[p5],
                    p8 ^ p9 ^ rotl1[p10], p9 ^ p10 ^ rotl1[p11], p10 ^ p11 ^ rotl1[p8], p11 ^ p8 ^ rotl1[p9],
                    p12 ^ p13 ^ rotl1[p14], p13 ^ p14 ^ rotl1[p15], p14 ^ p15 ^ rotl1[p12], p15 ^ p12 ^ rotl1[p13],
                ]
                s_int = int.from_bytes(state_bytes, "big") ^ rk_int
                if r < self.total_rounds - 1:
                    state_bytes = list(s_int.to_bytes(16, "big"))
                else:
                    state_bytes = list(s_int.to_bytes(16, "big"))
            else:
                perm_int = (
                    (p0 << 120) | (p1 << 112) | (p2 << 104) | (p3 << 96)
                    | (p4 << 88) | (p5 << 80) | (p6 << 72) | (p7 << 64)
                    | (p8 << 56) | (p9 << 48) | (p10 << 40) | (p11 << 32)
                    | (p12 << 24) | (p13 << 16) | (p14 << 8) | p15
                )
                ks_int = perm_int ^ rk_int
                out_int = p_int ^ ks_int
                return out_int.to_bytes(16, "big"), ks_int.to_bytes(16, "big")

        raise RuntimeError("Unreachable")

    def run_block(
        self,
        key: bytes,
        counter_block: bytes,
        payload_block: bytes,
        capture_trace: bool = False,
    ) -> Tuple[bytes, bytes, int, List[CycleSnapshot]]:
        """
        Execute a full 128-bit block through the hardware FSM until DONE=1.
        Returns (output_block, keystream_block, cycles_used, optional_trace).
        """
        if not capture_trace:
            if len(key) != 16 or len(counter_block) != 16 or len(payload_block) != 16:
                raise ValueError("Hardware bus expects exact 16-byte (128-bit) key, counter, and payload blocks.")
            out_blk, ks_blk = self._run_block_fast(key, counter_block, payload_block)
            return out_blk, ks_blk, 8, []

        self.load_inputs(key, counter_block, payload_block)
        trace: List[CycleSnapshot] = []
        while not self.done:
            snap = self.step_clock()
            trace.append(snap)
        return self.data_out_reg, self.keystream_reg, self.cycle, trace
