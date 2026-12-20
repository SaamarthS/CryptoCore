"""
Software Host Core for the Hardware-Accelerated Cryptographic Co-Processor.

Supports:
  - File loading (text, image, or arbitrary binary)
  - 16-byte (128-bit) block chunking & PKCS#7 padding
  - Hybrid Asymmetric + Symmetric Key Management:
      * HCRYPT2: X25519 Public/Private Key Exchange + Secret Password wrapping a fresh 128-bit HW Session Key
      * HCRYPT1: Symmetric PBKDF2 passphrase or raw 128-bit hex key (CLI / direct mode)
  - Host-to-Hardware bus communication with the Logisim FSM co-processor
  - GF(2^128) GHASH authentication tag computation & constant-time verification
"""

from __future__ import annotations

import hashlib
import hmac
import os
import struct
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple

from src.asym_keys import (
    decode_key,
    derive_wrapping_key,
    encode_key,
    x25519_public_from_private,
    x25519_raw,
)
from src.hardware_sim import CryptoCoProcessor

MAGIC_V1 = b"HCRYPT1\x00"
MAGIC_V2 = b"HCRYPT2\x00"
BLOCK_SIZE = 16
NONCE_SIZE = 12
SALT_SIZE = 16
TAG_SIZE = 16
PUB_KEY_SIZE = 32

FLAG_PBKDF2 = 0x01
FLAG_RAW_HEX = 0x02
FLAG_HYBRID_X25519 = 0x03

# GF(2^128) reduction polynomial R = 0xE1 << 120 (NIST SP 800-38D)
_GF128_R = 0xE1000000000000000000000000000000


class TamperError(ValueError):
    """Raised when GF(2^128) authentication tag verification or key unwrap fails."""


class ContainerFormatError(ValueError):
    """Raised when the encrypted container header or structure is invalid."""


def pkcs7_pad(data: bytes, block_size: int = BLOCK_SIZE) -> Tuple[List[bytes], int]:
    """Chunk payload into uniform 16-byte blocks with PKCS#7 padding."""
    pad_len = block_size - (len(data) % block_size)
    padded = data + bytes([pad_len] * pad_len)
    blocks = [padded[i : i + block_size] for i in range(0, len(padded), block_size)]
    return blocks, pad_len


def pkcs7_unpad(padded: bytes, block_size: int = BLOCK_SIZE) -> Tuple[bytes, int]:
    """Validate and strip PKCS#7 padding bytes."""
    if not padded or len(padded) % block_size != 0:
        raise ContainerFormatError("Decrypted payload is not aligned to 16-byte hardware blocks.")
    pad_len = padded[-1]
    if pad_len < 1 or pad_len > block_size:
        raise ContainerFormatError(f"Invalid PKCS#7 padding byte: {pad_len}.")
    if padded[-pad_len:] != bytes([pad_len] * pad_len):
        raise ContainerFormatError("Corrupted PKCS#7 padding sequence.")
    return padded[:-pad_len], pad_len


def gf128_mul(x: int, y: int) -> int:
    """Multiply two 128-bit field elements in GF(2^128) (NIST SP 800-38D)."""
    z = 0
    v = y
    for i in range(127, -1, -1):
        if (x >> i) & 1:
            z ^= v
        lsb = v & 1
        v >>= 1
        if lsb:
            v ^= _GF128_R
    return z


_GF128_REDUCE_4 = tuple(
    (
        (0x1C200000000000000000000000000000 if (r & 1) else 0)
        ^ (0x38400000000000000000000000000000 if (r & 2) else 0)
        ^ (0x70800000000000000000000000000000 if (r & 4) else 0)
        ^ (0xE1000000000000000000000000000000 if (r & 8) else 0)
    )
    for r in range(16)
)


def _gf128_mul_right4(v: int) -> int:
    return (v >> 4) ^ _GF128_REDUCE_4[v & 0xF]


def _build_shoup_4bit_table(h_int: int) -> List[int]:
    m = [0] * 16
    m[8] = h_int
    for i in (4, 2, 1):
        v = m[i * 2]
        m[i] = (v >> 1) ^ (_GF128_R if (v & 1) else 0)
    for i in range(1, 16):
        if i & (i - 1):
            lsb = i & -i
            m[i] = m[i ^ lsb] ^ m[lsb]
    return m


def compute_ghash(h_subkey: bytes, aad: bytes, ciphertext: bytes) -> bytes:
    """Compute 128-bit GHASH over AAD + Ciphertext + 64-bit lengths block (4-bit Shoup table)."""
    h_int = int.from_bytes(h_subkey, "big")
    tbl = _build_shoup_4bit_table(h_int)
    reduce4 = _GF128_REDUCE_4
    y = 0

    def _mul_h(val: int) -> int:
        z = 0
        for shift in range(0, 128, 4):
            z = ((z >> 4) ^ reduce4[z & 0xF]) ^ tbl[(val >> shift) & 0xF]
        return z

    def _absorb(buf: bytes) -> None:
        nonlocal y
        rem = len(buf) % BLOCK_SIZE
        if rem:
            buf = buf + b"\x00" * (BLOCK_SIZE - rem)
        for offset in range(0, len(buf), BLOCK_SIZE):
            blk = int.from_bytes(buf[offset : offset + BLOCK_SIZE], "big")
            y = _mul_h(y ^ blk)

    _absorb(aad)
    _absorb(ciphertext)

    len_block = ((len(aad) * 8) << 64) | (len(ciphertext) * 8)
    y = _mul_h(y ^ len_block)
    return y.to_bytes(BLOCK_SIZE, "big")


def derive_128bit_key(secret: str, salt: bytes | None = None) -> Tuple[bytes, int, bytes]:
    """Derive a 128-bit key from hex:... or passphrase via PBKDF2-HMAC-SHA256."""
    cleaned = secret.strip()
    if cleaned.lower().startswith("hex:"):
        raw = cleaned[4:].strip()
        if len(raw) != 32:
            raise ValueError("Hex key must be exactly 32 hex characters (128 bits).")
        return bytes.fromhex(raw), FLAG_RAW_HEX, b"\x00" * SALT_SIZE

    used_salt = salt if salt is not None else os.urandom(SALT_SIZE)
    if len(used_salt) != SALT_SIZE:
        raise ValueError("Salt must be 16 bytes.")
    key = hashlib.pbkdf2_hmac("sha256", cleaned.encode("utf-8"), used_salt, 100_000, dklen=16)
    return key, FLAG_PBKDF2, used_salt


def _safe_ascii(blk: bytes) -> str:
    return "".join(chr(b) if 32 <= b <= 126 else "." for b in blk)


def _pack_aad_v1(
    flag: int,
    nonce: bytes,
    salt: bytes,
    filename: str,
    original_size: int,
    ciphertext_size: int,
) -> bytes:
    fname_bytes = filename.encode("utf-8")[:65535]
    return (
        MAGIC_V1
        + struct.pack(">B", flag)
        + nonce
        + salt
        + struct.pack(">H", len(fname_bytes))
        + fname_bytes
        + struct.pack(">QQ", original_size, ciphertext_size)
    )


def _pack_aad_v2(
    eph_pub: bytes,
    nonce: bytes,
    salt: bytes,
    wrapped_hw_key: bytes,
    filename: str,
    original_size: int,
    ciphertext_size: int,
) -> bytes:
    fname_bytes = filename.encode("utf-8")[:65535]
    return (
        MAGIC_V2
        + struct.pack(">B", FLAG_HYBRID_X25519)
        + eph_pub
        + nonce
        + salt
        + wrapped_hw_key
        + struct.pack(">H", len(fname_bytes))
        + fname_bytes
        + struct.pack(">QQ", original_size, ciphertext_size)
    )


def inspect_container_version(container: bytes) -> str:
    if container.startswith(MAGIC_V2):
        return "v2"
    if container.startswith(MAGIC_V1):
        return "v1"
    raise ContainerFormatError("Invalid file format: not a valid .hcrypt encrypted container.")


def _unpack_container(container: bytes) -> Dict[str, Any]:
    version = inspect_container_version(container)
    if version == "v1":
        min_header = len(MAGIC_V1) + 1 + NONCE_SIZE + SALT_SIZE + 2 + 8 + 8 + TAG_SIZE
        if len(container) < min_header:
            raise ContainerFormatError("Truncated v1 .hcrypt container.")
        pos = len(MAGIC_V1)
        flag = container[pos]
        pos += 1
        nonce = container[pos : pos + NONCE_SIZE]
        pos += NONCE_SIZE
        salt = container[pos : pos + SALT_SIZE]
        pos += SALT_SIZE
        (fname_len,) = struct.unpack(">H", container[pos : pos + 2])
        pos += 2
        if pos + fname_len + 16 + TAG_SIZE > len(container):
            raise ContainerFormatError("Truncated .hcrypt header.")
        filename = container[pos : pos + fname_len].decode("utf-8", errors="replace")
        pos += fname_len
        original_size, ciphertext_size = struct.unpack(">QQ", container[pos : pos + 16])
        pos += 16
        aad_header = container[:pos]
        if len(container) != pos + ciphertext_size + TAG_SIZE:
            raise ContainerFormatError("Container size mismatch.")
        return {
            "version": "v1",
            "flag": flag,
            "nonce": nonce,
            "salt": salt,
            "filename": filename,
            "original_size": original_size,
            "ciphertext_size": ciphertext_size,
            "aad_header": aad_header,
            "ciphertext": container[pos : pos + ciphertext_size],
            "auth_tag": container[pos + ciphertext_size :],
        }

    # v2: Hybrid X25519 + Password
    min_header = len(MAGIC_V2) + 1 + PUB_KEY_SIZE + NONCE_SIZE + SALT_SIZE + BLOCK_SIZE + 2 + 16 + TAG_SIZE
    if len(container) < min_header:
        raise ContainerFormatError("Truncated .hcrypt container.")
    pos = len(MAGIC_V2)
    flag = container[pos]
    pos += 1
    if flag != FLAG_HYBRID_X25519:
        raise ContainerFormatError(f"Unsupported hybrid flag: {flag}")
    eph_pub = container[pos : pos + PUB_KEY_SIZE]
    pos += PUB_KEY_SIZE
    nonce = container[pos : pos + NONCE_SIZE]
    pos += NONCE_SIZE
    salt = container[pos : pos + SALT_SIZE]
    pos += SALT_SIZE
    wrapped_hw_key = container[pos : pos + BLOCK_SIZE]
    pos += BLOCK_SIZE
    (fname_len,) = struct.unpack(">H", container[pos : pos + 2])
    pos += 2
    if pos + fname_len + 16 + TAG_SIZE > len(container):
        raise ContainerFormatError("Truncated .hcrypt header.")
    filename = container[pos : pos + fname_len].decode("utf-8", errors="replace")
    pos += fname_len
    original_size, ciphertext_size = struct.unpack(">QQ", container[pos : pos + 16])
    pos += 16
    aad_header = container[:pos]
    if len(container) != pos + ciphertext_size + TAG_SIZE:
        raise ContainerFormatError("Container size mismatch.")
    return {
        "version": "v2",
        "flag": flag,
        "eph_pub": eph_pub,
        "nonce": nonce,
        "salt": salt,
        "wrapped_hw_key": wrapped_hw_key,
        "filename": filename,
        "original_size": original_size,
        "ciphertext_size": ciphertext_size,
        "aad_header": aad_header,
        "ciphertext": container[pos : pos + ciphertext_size],
        "auth_tag": container[pos + ciphertext_size :],
    }


@dataclass
class CryptoHost:
    """Host software manager orchestrating chunking, hardware acceleration, key wrapping, and GCM tagging."""

    coprocessor: CryptoCoProcessor = field(default_factory=CryptoCoProcessor)

    def _run_hw_encrypt_pipeline(
        self,
        data: bytes,
        hw_key: bytes,
        nonce: bytes,
    ) -> Dict[str, Any]:
        blocks, pad_len = pkcs7_pad(data, BLOCK_SIZE)
        total_cycles = 0

        _, h_subkey, c_h, _ = self.coprocessor.run_block(hw_key, b"\x00" * BLOCK_SIZE, b"\x00" * BLOCK_SIZE)
        _, j0_mask, c_j0, _ = self.coprocessor.run_block(
            hw_key, nonce + (1).to_bytes(4, "big"), b"\x00" * BLOCK_SIZE
        )
        total_cycles += c_h + c_j0

        ciphertext_blocks: List[bytes] = []
        chunk_previews: List[Dict[str, Any]] = []
        first_block_trace: List[Dict[str, Any]] = []

        total_blks = len(blocks)
        for idx, blk in enumerate(blocks):
            counter_blk = nonce + (idx + 2).to_bytes(4, "big")
            capture = idx == 0
            ct_blk, ks_blk, cycles, trace = self.coprocessor.run_block(
                hw_key, counter_blk, blk, capture_trace=capture
            )
            total_cycles += cycles
            ciphertext_blocks.append(ct_blk)
            if capture:
                first_block_trace = [s.to_dict() for s in trace]
            if idx < 40 or idx >= total_blks - 8:
                chunk_previews.append(
                    {
                        "block_index": idx,
                        "counter": idx + 2,
                        "plaintext_hex": blk.hex().upper(),
                        "plaintext_ascii": _safe_ascii(blk),
                        "keystream_hex": ks_blk.hex().upper(),
                        "ciphertext_hex": ct_blk.hex().upper(),
                        "contains_padding": idx == total_blks - 1,
                        "pad_bytes": pad_len if idx == total_blks - 1 else 0,
                    }
                )

        return {
            "blocks": blocks,
            "pad_len": pad_len,
            "ciphertext": b"".join(ciphertext_blocks),
            "h_subkey": h_subkey,
            "j0_mask": j0_mask,
            "total_cycles": total_cycles,
            "chunk_previews": chunk_previews,
            "first_block_trace": first_block_trace,
        }

    def _run_hw_decrypt_pipeline(
        self,
        parsed: Dict[str, Any],
        hw_key: bytes,
    ) -> Dict[str, Any]:
        nonce = parsed["nonce"]
        aad_header = parsed["aad_header"]
        ciphertext = parsed["ciphertext"]
        received_tag = parsed["auth_tag"]

        if len(ciphertext) % BLOCK_SIZE != 0:
            raise ContainerFormatError("Ciphertext is not aligned to 16-byte hardware blocks.")

        total_cycles = 0
        _, h_subkey, c_h, _ = self.coprocessor.run_block(hw_key, b"\x00" * BLOCK_SIZE, b"\x00" * BLOCK_SIZE)
        _, j0_mask, c_j0, _ = self.coprocessor.run_block(
            hw_key, nonce + (1).to_bytes(4, "big"), b"\x00" * BLOCK_SIZE
        )
        total_cycles += c_h + c_j0

        ghash_val = compute_ghash(h_subkey, aad_header, ciphertext)
        expected_tag = bytes(a ^ b for a, b in zip(ghash_val, j0_mask))

        if not hmac.compare_digest(expected_tag, received_tag):
            raise TamperError(
                "ACCESS DENIED: Private Key, Password, or File Integrity Seal does not match."
            )

        num_blocks = len(ciphertext) // BLOCK_SIZE
        plaintext_blocks: List[bytes] = []
        chunk_previews: List[Dict[str, Any]] = []
        first_block_trace: List[Dict[str, Any]] = []

        for idx in range(num_blocks):
            ct_blk = ciphertext[idx * BLOCK_SIZE : (idx + 1) * BLOCK_SIZE]
            counter_blk = nonce + (idx + 2).to_bytes(4, "big")
            capture = idx == 0
            pt_blk, ks_blk, cycles, trace = self.coprocessor.run_block(
                hw_key, counter_blk, ct_blk, capture_trace=capture
            )
            total_cycles += cycles
            plaintext_blocks.append(pt_blk)
            if capture:
                first_block_trace = [s.to_dict() for s in trace]
            if idx < 40 or idx >= num_blocks - 8:
                chunk_previews.append(
                    {
                        "block_index": idx,
                        "counter": idx + 2,
                        "ciphertext_hex": ct_blk.hex().upper(),
                        "keystream_hex": ks_blk.hex().upper(),
                        "plaintext_hex": pt_blk.hex().upper(),
                        "plaintext_ascii": _safe_ascii(pt_blk),
                        "contains_padding": idx == num_blocks - 1,
                    }
                )

        padded_plaintext = b"".join(plaintext_blocks)
        restored, pad_len = pkcs7_unpad(padded_plaintext, BLOCK_SIZE)

        return {
            "restored_bytes": restored,
            "pad_len": pad_len,
            "num_blocks": num_blocks,
            "expected_tag_hex": expected_tag.hex().upper(),
            "received_tag_hex": received_tag.hex().upper(),
            "total_cycles": total_cycles,
            "chunk_previews": chunk_previews,
            "first_block_trace": first_block_trace,
        }

    def encrypt_shared(
        self,
        data: bytes,
        recipient_public_key: str,
        password: str,
        filename: str = "payload.bin",
    ) -> Dict[str, Any]:
        """
        Lock & seal data for sharing using Recipient's X25519 Public Key + Secret Password.
        Only the holder of the matching Private Key AND Secret Password can unlock it.
        """
        if not password or not password.strip():
            raise ValueError("Secret key / password cannot be empty.")
        t0 = time.perf_counter()

        recip_pub_bytes = decode_key(recipient_public_key, "PUB")
        eph_priv = os.urandom(32)
        eph_pub = x25519_public_from_private(eph_priv)
        shared_secret = x25519_raw(eph_priv, recip_pub_bytes)

        salt = os.urandom(SALT_SIZE)
        nonce = os.urandom(NONCE_SIZE)
        hw_session_key = os.urandom(BLOCK_SIZE)
        kek = derive_wrapping_key(shared_secret, password.strip(), salt)
        wrapped_hw_key = bytes(a ^ b for a, b in zip(hw_session_key, kek))

        hw_res = self._run_hw_encrypt_pipeline(data, hw_session_key, nonce)
        ciphertext = hw_res["ciphertext"]

        aad_header = _pack_aad_v2(
            eph_pub=eph_pub,
            nonce=nonce,
            salt=salt,
            wrapped_hw_key=wrapped_hw_key,
            filename=filename,
            original_size=len(data),
            ciphertext_size=len(ciphertext),
        )
        ghash_val = compute_ghash(hw_res["h_subkey"], aad_header, ciphertext)
        auth_tag = bytes(a ^ b for a, b in zip(ghash_val, hw_res["j0_mask"]))
        container = aad_header + ciphertext + auth_tag
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        return {
            "version": "v2",
            "container_bytes": container,
            "filename": filename,
            "original_size": len(data),
            "padded_size": len(ciphertext),
            "pad_bytes_added": hw_res["pad_len"],
            "num_blocks": len(hw_res["blocks"]),
            "container_size": len(container),
            "nonce_hex": nonce.hex().upper(),
            "salt_hex": salt.hex().upper(),
            "eph_public_key": encode_key("PUB", eph_pub),
            "h_subkey_hex": hw_res["h_subkey"].hex().upper(),
            "auth_tag_hex": auth_tag.hex().upper(),
            "key_fingerprint": hashlib.sha256(hw_session_key).hexdigest()[:16].upper(),
            "total_hw_cycles": hw_res["total_cycles"],
            "cycles_per_block": 8,
            "elapsed_ms": elapsed_ms,
            "chunk_previews": hw_res["chunk_previews"],
            "first_block_trace": hw_res["first_block_trace"],
        }

    def decrypt_shared(
        self,
        container: bytes,
        recipient_private_key: str,
        password: str,
    ) -> Dict[str, Any]:
        """Unlock a shared v2 .hcrypt file using Recipient Private Key + Secret Password."""
        if not password or not password.strip():
            raise ValueError("Secret key / password cannot be empty.")
        t0 = time.perf_counter()
        parsed = _unpack_container(container)
        if parsed["version"] != "v2":
            raise ContainerFormatError("Container is v1 symmetric format; switch to symmetric key mode.")

        priv_bytes = decode_key(recipient_private_key, "PRIV")
        shared_secret = x25519_raw(priv_bytes, parsed["eph_pub"])
        kek = derive_wrapping_key(shared_secret, password.strip(), parsed["salt"])
        hw_session_key = bytes(a ^ b for a, b in zip(parsed["wrapped_hw_key"], kek))

        dec_res = self._run_hw_decrypt_pipeline(parsed, hw_session_key)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        return {
            "version": "v2",
            "restored_bytes": dec_res["restored_bytes"],
            "filename": parsed["filename"],
            "original_size": parsed["original_size"],
            "restored_size": len(dec_res["restored_bytes"]),
            "pad_bytes_stripped": dec_res["pad_len"],
            "num_blocks": dec_res["num_blocks"],
            "nonce_hex": parsed["nonce"].hex().upper(),
            "expected_tag_hex": dec_res["expected_tag_hex"],
            "received_tag_hex": dec_res["received_tag_hex"],
            "tag_verified": True,
            "total_hw_cycles": dec_res["total_cycles"],
            "cycles_per_block": 8,
            "elapsed_ms": elapsed_ms,
            "chunk_previews": dec_res["chunk_previews"],
            "first_block_trace": dec_res["first_block_trace"],
        }

    # --- Legacy v1 symmetric API (CLI / direct symmetric support) ---

    def encrypt_bytes(
        self,
        data: bytes,
        secret: str,
        filename: str = "payload.bin",
        nonce: bytes | None = None,
    ) -> Dict[str, Any]:
        t0 = time.perf_counter()
        key, flag, salt = derive_128bit_key(secret)
        used_nonce = nonce if nonce is not None else os.urandom(NONCE_SIZE)
        if len(used_nonce) != NONCE_SIZE:
            raise ValueError("Nonce must be 12 bytes (96 bits).")

        hw_res = self._run_hw_encrypt_pipeline(data, key, used_nonce)
        ciphertext = hw_res["ciphertext"]
        aad_header = _pack_aad_v1(
            flag=flag,
            nonce=used_nonce,
            salt=salt,
            filename=filename,
            original_size=len(data),
            ciphertext_size=len(ciphertext),
        )
        ghash_val = compute_ghash(hw_res["h_subkey"], aad_header, ciphertext)
        auth_tag = bytes(a ^ b for a, b in zip(ghash_val, hw_res["j0_mask"]))
        container = aad_header + ciphertext + auth_tag
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        return {
            "version": "v1",
            "container_bytes": container,
            "filename": filename,
            "original_size": len(data),
            "padded_size": len(ciphertext),
            "pad_bytes_added": hw_res["pad_len"],
            "num_blocks": len(hw_res["blocks"]),
            "container_size": len(container),
            "nonce_hex": used_nonce.hex().upper(),
            "salt_hex": salt.hex().upper(),
            "h_subkey_hex": hw_res["h_subkey"].hex().upper(),
            "auth_tag_hex": auth_tag.hex().upper(),
            "key_fingerprint": hashlib.sha256(key).hexdigest()[:16].upper(),
            "total_hw_cycles": hw_res["total_cycles"],
            "cycles_per_block": 8,
            "elapsed_ms": elapsed_ms,
            "chunk_previews": hw_res["chunk_previews"],
            "first_block_trace": hw_res["first_block_trace"],
        }

    def decrypt_bytes(self, container: bytes, secret: str) -> Dict[str, Any]:
        t0 = time.perf_counter()
        parsed = _unpack_container(container)
        if parsed["version"] != "v1":
            raise ContainerFormatError("This container requires a Private Key + Secret Password.")
        if parsed["flag"] == FLAG_RAW_HEX and not secret.strip().lower().startswith("hex:"):
            raise ValueError("Container was encrypted with a raw 128-bit hex key (prefix with 'hex:').")

        key, _, _ = derive_128bit_key(secret, salt=parsed["salt"])
        dec_res = self._run_hw_decrypt_pipeline(parsed, key)
        elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)

        return {
            "version": "v1",
            "restored_bytes": dec_res["restored_bytes"],
            "filename": parsed["filename"],
            "original_size": parsed["original_size"],
            "restored_size": len(dec_res["restored_bytes"]),
            "pad_bytes_stripped": dec_res["pad_len"],
            "num_blocks": dec_res["num_blocks"],
            "nonce_hex": parsed["nonce"].hex().upper(),
            "expected_tag_hex": dec_res["expected_tag_hex"],
            "received_tag_hex": dec_res["received_tag_hex"],
            "tag_verified": True,
            "total_hw_cycles": dec_res["total_cycles"],
            "cycles_per_block": 8,
            "elapsed_ms": elapsed_ms,
            "chunk_previews": dec_res["chunk_previews"],
            "first_block_trace": dec_res["first_block_trace"],
        }
