import argparse
from getpass import getpass
from pathlib import Path
from host.frame import REFERENCE, SIMULATOR
from host.service import execute


def main() -> None:
    parser = argparse.ArgumentParser(description="CryptoCore authenticated file processing")
    parser.add_argument("operation", choices=["encrypt", "decrypt"])
    parser.add_argument("cipher", choices=["LFSR", "SPN", "AES-128/GCM"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--engine", choices=[REFERENCE, SIMULATOR], default=REFERENCE)
    args = parser.parse_args()
    try:
        key = bytes.fromhex(getpass("Cipher key or seed (hex): "))
        mac = b"" if args.cipher == "AES-128/GCM" else bytes.fromhex(getpass("Independent HMAC key (64 hex digits): "))
        result = execute(args.source.read_bytes(), args.cipher, key, mac, args.engine,
                         args.operation == "decrypt")
        with args.destination.open("xb") as output:
            output.write(result.data)
        print(f"{args.engine} | {len(result.data)} output bytes | {result.seconds:.3f} s")
        if result.simulation.launches:
            print(f"{result.simulation.rising_edges} measured rising edges")
    except (ValueError, OSError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
