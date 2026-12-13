"""Shared dashboard and CLI operation. All previews can be derived from these bytes."""
from dataclasses import dataclass
from time import perf_counter
from crypto import gcm
from host import frame
from integration.logisim import Measurements, measure


@dataclass
class Result:
    data: bytes
    payload: bytes
    seconds: float
    simulation: Measurements


def execute(data: bytes, algorithm: str, key: bytes, mac_key: bytes, engine: str,
            decrypt: bool = False) -> Result:
    started = perf_counter()
    with measure() as stats:
        if algorithm == "AES-128/GCM":
            result = (gcm.open_frame if decrypt else gcm.seal)(data, key, engine)
            payload = data[16:-16] if decrypt else result[16:-16]
        else:
            if algorithm not in frame.MODES or len(key) != 1:
                raise ValueError("The selected educational cipher requires one key byte")
            if decrypt:
                result = frame.decrypt(data, key[0], mac_key, engine)
                if data[4] != frame.MODES[algorithm]:
                    raise ValueError("The authenticated frame uses a different cipher")
            else:
                result = frame.encrypt(data, algorithm, key[0], mac_key, engine)
            payload = (data if decrypt else result)[frame.HEADER.size:-32]
    return Result(result, payload, perf_counter() - started, stats)
