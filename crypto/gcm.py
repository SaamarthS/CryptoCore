"""96-bit-IV, 128-bit-tag GCM. The simulation backend delegates AES to Logisim."""
import hmac
import secrets
import xml.etree.ElementTree as ET
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from host.frame import REFERENCE, SIMULATOR
from integration.logisim import CIRCUITS, constant, run


def aes_block(block: bytes, key: bytes) -> bytes:
    if len(block) != 16 or len(key) != 16:
        raise ValueError("AES-128 needs 16-byte blocks and keys")
    sheet = ET.parse(CIRCUITS / "aes128.circ")
    for i, (data, secret) in enumerate(zip(block, key)):
        constant(sheet, f"DATA{i}", data)
        constant(sheet, f"KEY{i}", secret)
    rows = run(sheet, "table,halt").splitlines()
    if not rows:
        raise RuntimeError("Empty AES simulator trace")
    fields = rows[-1].replace(" ", "").split("\t")
    if len(fields) != 19 or fields[-2:] != ["0", "1"]:
        raise RuntimeError("Invalid AES completion trace")
    if any(len(f) != 8 or set(f) - {"0", "1"} for f in fields[:16]):
        raise RuntimeError("Invalid AES data pin")
    return bytes(int(f, 2) for f in fields[:16])


def multiply(x: int, y: int) -> int:
    result = 0
    for bit in range(127, -1, -1):
        if (x >> bit) & 1:
            result ^= y
        y = (y >> 1) ^ (0xe1000000000000000000000000000000 if y & 1 else 0)
    return result


def ghash(h: bytes, aad: bytes, ciphertext: bytes) -> bytes:
    state = 0
    field_key = int.from_bytes(h, "big")
    lengths = (8 * len(aad)).to_bytes(8, "big") + (8 * len(ciphertext)).to_bytes(8, "big")
    for part in (aad, ciphertext, lengths):
        for start in range(0, len(part), 16):
            block = part[start:start + 16].ljust(16, b"\x00")
            state = multiply(state ^ int.from_bytes(block, "big"), field_key)
    return state.to_bytes(16, "big")


def xor_bytes(data: bytes, mask: bytes) -> bytes:
    return bytes(a ^ b for a, b in zip(data, mask))


def process(data: bytes, key: bytes, nonce: bytes, aad: bytes, engine: str,
            decrypt: bool = False) -> bytes:
    if len(key) != 16 or len(nonce) != 12:
        raise ValueError("Use a 16-byte AES key and a 12-byte nonce")
    if decrypt and len(data) < 16:
        raise ValueError("Truncated GCM tag")
    size = len(data) - (16 if decrypt else 0)
    if size > ((1 << 32) - 2) * 16 or len(aad) >= 1 << 61:
        raise ValueError("GCM message exceeds its length limit")
    if engine == REFERENCE:
        cipher = AESGCM(key)
        try:
            return (cipher.decrypt if decrypt else cipher.encrypt)(nonce, data, aad)
        except InvalidTag as error:
            raise ValueError("GCM authentication failed") from error
    if engine != SIMULATOR:
        raise ValueError("Unavailable execution mode")
    h = aes_block(bytes(16), key)
    tag_mask = aes_block(nonce + bytes.fromhex("00000001"), key)
    if decrypt:
        ciphertext, tag = data[:-16], data[-16:]
        if not hmac.compare_digest(xor_bytes(tag_mask, ghash(h, aad, ciphertext)), tag):
            raise ValueError("GCM authentication failed")
        data = ciphertext
    output = bytearray()
    for start in range(0, len(data), 16):
        counter = nonce + (2 + start // 16).to_bytes(4, "big")
        output.extend(xor_bytes(data[start:start+16], aes_block(counter, key)))
    result = bytes(output)
    return result if decrypt else result + xor_bytes(tag_mask, ghash(h, aad, result))


def seal(data: bytes, key: bytes, engine: str) -> bytes:
    nonce = secrets.token_bytes(12)
    return b"CCG1" + nonce + process(data, key, nonce, b"CCG1", engine)


def open_frame(data: bytes, key: bytes, engine: str) -> bytes:
    if len(data) < 32 or data[:4] != b"CCG1":
        raise ValueError("Invalid GCM frame")
    return process(data[16:], key, data[4:16], b"CCG1", engine, True)
