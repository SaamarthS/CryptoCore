"""
Pure-Python RFC 7748 X25519 Elliptic-Curve Diffie-Hellman (Curve25519).

Provides public/private keypair generation and shared-secret derivation
so encrypted payloads can be safely shared with a recipient's Public Key
and unlocked only with the matching Private Key + Secret Password.
"""

from __future__ import annotations

import base64
import hashlib
import os
from typing import Tuple

_P = (1 << 255) - 19
_A24 = 121665
_BASE_U = 9


def _clamp_scalar(k: bytes) -> int:
    b = bytearray(k)
    b[0] &= 248
    b[31] &= 127
    b[31] |= 64
    return int.from_bytes(b, "little")


def _decode_u(u_bytes: bytes) -> int:
    b = bytearray(u_bytes)
    b[31] &= 127
    return int.from_bytes(b, "little") % _P


def _cswap(swap: int, x2: int, x3: int) -> Tuple[int, int]:
    mask = -swap
    dummy = mask & (x2 ^ x3)
    return x2 ^ dummy, x3 ^ dummy


def x25519_raw(scalar_bytes: bytes, u_bytes: bytes) -> bytes:
    """Compute X25519(k, u) per RFC 7748 Section 5."""
    if len(scalar_bytes) != 32 or len(u_bytes) != 32:
        raise ValueError("X25519 inputs must be 32 bytes.")
    k = _clamp_scalar(scalar_bytes)
    u = _decode_u(u_bytes)

    x1 = u
    x2 = 1
    z2 = 0
    x3 = u
    z3 = 1
    swap = 0

    for t in range(254, -1, -1):
        kt = (k >> t) & 1
        swap ^= kt
        x2, x3 = _cswap(swap, x2, x3)
        z2, z3 = _cswap(swap, z2, z3)
        swap = kt

        A = (x2 + z2) % _P
        AA = (A * A) % _P
        B = (x2 - z2) % _P
        BB = (B * B) % _P
        E = (AA - BB) % _P
        C = (x3 + z3) % _P
        D = (x3 - z3) % _P
        DA = (D * A) % _P
        CB = (C * B) % _P
        x3 = pow(DA + CB, 2, _P)
        z3 = (x1 * pow(DA - CB, 2, _P)) % _P
        x2 = (AA * BB) % _P
        z2 = (E * (AA + _A24 * E)) % _P

    x2, x3 = _cswap(swap, x2, x3)
    z2, z3 = _cswap(swap, z2, z3)

    res = (x2 * pow(z2, _P - 2, _P)) % _P
    return res.to_bytes(32, "little")


def x25519_public_from_private(priv_bytes: bytes) -> bytes:
    base = _BASE_U.to_bytes(32, "little")
    return x25519_raw(priv_bytes, base)


def encode_key(prefix: str, raw: bytes) -> str:
    token = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{prefix}-{token}"


def decode_key(key_str: str, expected_prefix: str) -> bytes:
    cleaned = key_str.strip()
    prefix = f"{expected_prefix}-"
    if not cleaned.startswith(prefix):
        raise ValueError(f"Key must start with '{prefix}'.")
    body = cleaned[len(prefix) :]
    pad = "=" * ((4 - len(body) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(body + pad)
    except Exception as exc:
        raise ValueError(f"Invalid {expected_prefix} key encoding.") from exc
    if len(raw) != 32:
        raise ValueError(f"Invalid {expected_prefix} key length (expected 32 bytes).")
    return raw


def generate_keypair() -> Tuple[str, str]:
    """Generate an X25519 (public_key, private_key) string pair."""
    priv = os.urandom(32)
    pub = x25519_public_from_private(priv)
    return encode_key("PUB", pub), encode_key("PRIV", priv)


def derive_wrapping_key(shared_secret: bytes, password: str, salt: bytes) -> bytes:
    """Derive a 16-byte key-wrapping key from ECDH shared secret + user password."""
    ikm = shared_secret + b"|" + password.encode("utf-8")
    return hashlib.pbkdf2_hmac("sha256", ikm, salt, 50_000, dklen=16)
