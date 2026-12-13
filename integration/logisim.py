"""Drive Logisim Evolution 3.7.2 in a separate process; consume its pin trace."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import os
from time import perf_counter
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import xml.etree.ElementTree as ET

CIRCUITS = Path(__file__).resolve().parents[1] / "hardware" / "logisim"


@dataclass
class Measurements:
    rising_edges: int = 0
    launches: int = 0
    simulator_seconds: float = 0


_current = ContextVar("simulator_measurements", default=None)


@contextmanager
def measure():
    stats = Measurements()
    token = _current.set(stats)
    try:
        yield stats
    finally:
        _current.reset(token)


def command() -> list[str]:
    jar = os.environ.get("LOGISIM_JAR")
    if not jar:
        candidates = sorted((Path.home() / "Downloads/logisim-evolution").glob("*/app/logisim-evolution-3.7.2-all.jar"))
        jar = str(candidates[0]) if candidates else None
    if not jar or not Path(jar).is_file():
        raise RuntimeError("Set LOGISIM_JAR to the installed Logisim Evolution 3.7.2 JAR")
    java = os.environ.get("JAVA_EXE")
    if not java and os.name == "nt":
        jdks = sorted(Path(os.environ.get("ProgramFiles", "C:/Program Files")).glob("Java/jdk-*/bin/java.exe"))
        java = str(jdks[-1]) if jdks else None
    java = java or shutil.which("java")
    if not java:
        raise RuntimeError("Set JAVA_EXE to a Java executable")
    return [java, "-Djava.awt.headless=true", "-jar", jar]


def run(sheet: ET.ElementTree, tty: str, ram: bytes | None = None) -> str:
    with TemporaryDirectory(prefix="cryptocore-") as directory:
        path = Path(directory) / "transaction.circ"
        sheet.write(path, encoding="utf-8", xml_declaration=True)
        args = [*command(), str(path), "--tty", tty]
        if ram is not None:
            image = Path(directory) / "input.hex"
            image.write_text(raw_image(ram), encoding="ascii")
            args += ["--load", str(image)]
        started = perf_counter()
        try:
            result = subprocess.run(args, capture_output=True,
                                    text=True, timeout=30, check=True)
        except subprocess.CalledProcessError as error:
            raise RuntimeError("Logisim failed: " + error.stderr.strip()[-700:]) from error
        except subprocess.TimeoutExpired as error:
            raise RuntimeError("Logisim did not finish the transaction in 30 seconds") from error
        stats = _current.get()
        if stats is not None:
            stats.launches += 1
            stats.simulator_seconds += perf_counter() - started
            if tty == "table,halt":
                last = "0"
                for line in result.stdout.splitlines():
                    clock = line.split("\t")[-3].strip()
                    stats.rising_edges += int(last == "0" and clock == "1")
                    last = clock
        return result.stdout


def component(sheet, kind, label):
    for node in sheet.iter("comp"):
        if node.get("name") == kind and node.find(f"a[@name='label'][@val='{label}']") is not None:
            return node
    raise ValueError(f"Missing {kind} component {label}")


def constant(sheet, name, value):
    component(sheet, "Constant", name).find("a[@name='value']").set("val", hex(value))


def raw_image(words: bytes) -> str:
    return "v2.0 raw\n" + " ".join(f"{word:02x}" for word in words) + "\n"


def memory(sheet, name, words, width):
    node = component(sheet, "ROM", name).find("a[@name='contents']")
    node.text = f"addr/data: 8 {width}\n" + " ".join(f"{word:x}" for word in words)


def xor(a: int, b: int) -> int:
    if a not in (0, 1) or b not in (0, 1):
        raise ValueError("XOR inputs must each be one bit")
    sheet = ET.parse(CIRCUITS / "xor.circ")
    constant(sheet, "A", a)
    constant(sheet, "B", b)
    lines = run(sheet, "table").split()
    if len(lines) != 2 or lines[0] != "result" or lines[1] not in {"0", "1"}:
        raise RuntimeError("Invalid XOR trace")
    return int(lines[1])


def transaction(data: bytes, algorithm: str, key: int, inverse: bool) -> tuple[bytes, int]:
    if not 1 <= len(data) <= 256:
        raise ValueError("A batch holds 1..256 bytes")
    stream = algorithm == "LFSR"
    file = "lfsr_batch" if stream else ("spn_inverse" if inverse else "spn")
    sheet = ET.parse(CIRCUITS / f"{file}.circ")
    constant(sheet, "SEED" if stream else "KEY", key)

    memory(sheet, "LAST", bytes(len(data) - 1) + b"\x01", 1)
    trace = run(sheet, "table,halt", data)
    output = bytearray()
    continuation = key
    widths = [8, 8, 1, 1, 1] if stream else [8, 1, 1, 1]
    for line in trace.splitlines():
        fields = line.replace(" ", "").split("\t")
        if [len(field) for field in fields] != widths or any(set(f) - {"0", "1"} for f in fields):
            raise RuntimeError("Invalid or undefined simulator pin values")
        if fields[-1] == "1" and fields[-3] == "1":
            if fields[-2] != "0":
                raise RuntimeError("Conflicting busy and done signals")
            output.append(int(fields[0], 2))
            if stream:
                continuation = int(fields[1], 2)
    if len(output) != len(data):
        raise RuntimeError(f"Expected {len(data)} completion pulses, received {len(output)}")
    return bytes(output), continuation


def simulate(data: bytes, algorithm: str, key: int, inverse: bool = False) -> bytes:
    if algorithm not in {"LFSR", "SPN"} or type(key) is not int or not 0 <= key <= 255:
        raise ValueError("Invalid algorithm or key")
    if algorithm == "LFSR" and key == 0:
        raise ValueError("Zero seed locks the register")
    command()
    output = bytearray()
    for start in range(0, len(data), 256):
        block, key = transaction(data[start:start + 256], algorithm, key, inverse)
        output.extend(block)
    return bytes(output)
