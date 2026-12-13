"""Byte-sized teaching ciphers. Bit indices start at the least-significant bit."""
SBOX = (12, 5, 6, 11, 9, 0, 10, 13, 3, 14, 15, 8, 4, 7, 1, 2)
INV = tuple(SBOX.index(i) for i in range(16))
PERM = (0, 2, 4, 6, 1, 3, 5, 7)
UNPERM = tuple(PERM.index(i) for i in range(8))


def byte(value: int) -> int:
    if type(value) is not int or not 0 <= value < 256:
        raise ValueError("Expected an unsigned byte")
    return value


def stream(data: bytes, seed: int) -> tuple[bytes, int]:
    state = byte(seed)
    if state == 0:
        raise ValueError("The LFSR seed must be nonzero")
    output = bytearray()
    for value in data:
        mixed = value
        for bit in range(8):
            mixed ^= (state & 1) << bit
            feedback = (state & 0x1D).bit_count() & 1
            state = (state >> 1) | (feedback << 7)
        output.append(mixed)
    return bytes(output), state


def substitute(value: int, table: tuple[int, ...]) -> int:
    return table[value >> 4] << 4 | table[value & 15]


def permute(value: int, destinations: tuple[int, ...]) -> int:
    return sum(((value >> src) & 1) << dst for src, dst in enumerate(destinations))


def round_keys(key: int) -> tuple[int, int, int]:
    byte(key)
    return key, ((key << 1) & 255) | key >> 7, ((key << 2) & 255) | key >> 6


def spn_trace(value: int, key: int, decrypt: bool = False) -> dict[str, int]:
    byte(value)
    k0, k1, k2 = round_keys(key)
    if decrypt:
        last = substitute(value ^ k2, INV)
        first = permute(last ^ k1, UNPERM)
        return {"Undo final round": last, "Undo permutation": first,
                "Output": substitute(first, INV) ^ k0}
    white = value ^ k0
    sub = substitute(white, SBOX)
    first = permute(sub, PERM) ^ k1
    return {"Whiten": white, "Substitute": sub, "Round one": first,
            "Output": substitute(first, SBOX) ^ k2}


def spn(data: bytes, key: int, decrypt: bool = False) -> bytes:
    byte(key)
    return bytes(spn_trace(value, key, decrypt)["Output"] for value in data)
