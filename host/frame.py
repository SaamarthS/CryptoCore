"""Versioned binary envelope. Verification always precedes decryption."""
import hmac
import struct
from crypto.reference import byte, spn, stream

HEADER = struct.Struct(">4sBQ")
MODES = {"LFSR": 1, "SPN": 2}
REFERENCE = "SOFTWARE_REFERENCE"
SIMULATOR = "LOGISIM_SIMULATION"


def validate(algorithm: str, key: int, mac_key: bytes, engine: str) -> None:
    byte(key)
    if algorithm not in MODES or (algorithm == "LFSR" and key == 0):
        raise ValueError("Unsupported algorithm or invalid seed")
    if len(mac_key) != 32:
        raise ValueError("Supply 32 bytes for the independent HMAC key")
    if engine not in (REFERENCE, SIMULATOR):
        raise ValueError("Unavailable execution mode")


def transform(data: bytes, algorithm: str, key: int, decrypt: bool, engine: str) -> bytes:
    if engine == SIMULATOR:
        from integration.logisim import simulate
        return simulate(data, algorithm, key, decrypt)
    if algorithm == "LFSR":
        return stream(data, key)[0]
    return spn(data, key, decrypt)


def tag(body: bytes, key: int, mac_key: bytes) -> bytes:
    return hmac.digest(mac_key, bytes([key]) + body, "sha256")


def encrypt(data: bytes, algorithm: str, key: int, mac_key: bytes,
            engine: str = REFERENCE) -> bytes:
    validate(algorithm, key, mac_key, engine)
    body = HEADER.pack(b"CCR1", MODES[algorithm], len(data))
    body += transform(data, algorithm, key, False, engine)
    return body + tag(body, key, mac_key)


def decrypt(frame: bytes, key: int, mac_key: bytes, engine: str = REFERENCE) -> bytes:
    if len(frame) < HEADER.size + 32:
        raise ValueError("Truncated frame")
    body, received = frame[:-32], frame[-32:]
    byte(key)
    if len(mac_key) != 32 or not hmac.compare_digest(received, tag(body, key, mac_key)):
        raise ValueError("Integrity verification failed")
    magic, mode, length = HEADER.unpack_from(body)
    algorithms = {number: name for name, number in MODES.items()}
    if magic != b"CCR1" or mode not in algorithms or len(body) != HEADER.size + length:
        raise ValueError("Invalid frame header")
    algorithm = algorithms[mode]
    validate(algorithm, key, mac_key, engine)
    return transform(body[HEADER.size:], algorithm, key, True, engine)
