"""Print comparable measurements for the same deterministic bytes and public keys."""
from host.frame import REFERENCE, SIMULATOR
from host.service import execute


def main():
    data = bytes(range(32))
    print("cipher,engine,bytes,host_total_s,simulator_process_s,rising_edges,jvm_launches")
    for algorithm in ("LFSR", "SPN", "AES-128/GCM"):
        key = bytes(16) if algorithm == "AES-128/GCM" else b"\x01"
        for engine in (REFERENCE, SIMULATOR):
            result = execute(data, algorithm, key, bytes(32), engine)
            stats = result.simulation
            print(f"{algorithm},{engine},{len(data)},{result.seconds:.6f},"
                  f"{stats.simulator_seconds:.6f},{stats.rising_edges},{stats.launches}")


if __name__ == "__main__":
    main()
