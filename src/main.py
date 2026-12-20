"""
Unified Entrypoint for the Hardware-Accelerated Cryptographic Co-Processor.

Usage:
  - No arguments (default): Starts the FastAPI dashboard on 127.0.0.1:8765 and opens the UI in the browser.
  - `--no-browser`: Starts the server without opening a browser window.
  - `--port <port>`: Choose server port (default 8765, auto-picks free port if busy).
  - `--cli encrypt <input_file> <output_file> --key <secret>`: CLI encryption.
  - `--cli decrypt <input_file> <output_file> --key <secret>`: CLI decryption & verification.
  - `--test`: Runs the automated test suite.
"""

from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.circ_generator import save_circ_file
from src.crypto_host import CryptoHost, TamperError


def _find_free_port(preferred: int) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        if s.connect_ex(("127.0.0.1", preferred)) != 0:
            return preferred
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _open_browser_when_ready(url: str) -> None:
    for _ in range(40):
        try:
            with socket.create_connection(("127.0.0.1", int(url.split(":")[-1])), timeout=0.25):
                break
        except OSError:
            time.sleep(0.15)
    webbrowser.open(url)


def run_cli(args: argparse.Namespace) -> int:
    save_circ_file(BASE_DIR / "hardware" / "crypto_coprocessor.circ")
    host = CryptoHost()
    in_path = Path(args.input_file)
    out_path = Path(args.output_file)

    if not in_path.exists():
        print(f"[ERROR] Input file not found: {in_path}", file=sys.stderr)
        return 1

    raw = in_path.read_bytes()
    if args.action == "encrypt":
        res = host.encrypt_bytes(raw, secret=args.key, filename=in_path.name)
        out_path.write_bytes(res["container_bytes"])
        print(
            f"[SEALED] {in_path.name} ({res['original_size']}B) -> {out_path} ({res['container_size']}B) | "
            f"{res['num_blocks']} blocks | {res['total_hw_cycles']} HW cycles | Tag: {res['auth_tag_hex']}"
        )
        return 0
    elif args.action == "decrypt":
        try:
            res = host.decrypt_bytes(raw, secret=args.key)
        except TamperError as exc:
            print(f"[TAMPER DETECTED] {exc}", file=sys.stderr)
            return 2
        except Exception as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1
        out_path.write_bytes(res["restored_bytes"])
        print(
            f"[VERIFIED & UNLOCKED] {res['filename']} ({res['restored_size']}B) -> {out_path} | "
            f"{res['total_hw_cycles']} HW cycles | Tag OK"
        )
        return 0
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Hardware-Accelerated Cryptographic Co-Processor")
    parser.add_argument("--port", type=int, default=8765, help="Server port (default: 8765)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-launch browser")
    parser.add_argument("--test", action="store_true", help="Run automated verification tests")
    sub = parser.add_subparsers(dest="mode")

    cli_p = sub.add_parser("cli", help="Headless CLI encrypt/decrypt")
    cli_p.add_argument("action", choices=["encrypt", "decrypt"])
    cli_p.add_argument("input_file")
    cli_p.add_argument("output_file")
    cli_p.add_argument("--key", required=True, help="Passphrase or hex:<32-hex-chars>")

    args = parser.parse_args()

    if args.test:
        return subprocess.call([sys.executable, "-m", "unittest", "discover", "-s", str(BASE_DIR / "tests"), "-v"])

    if args.mode == "cli":
        return run_cli(args)

    # Ensure .circ file is freshly generated before booting server
    save_circ_file(BASE_DIR / "hardware" / "crypto_coprocessor.circ")

    import uvicorn

    port = _find_free_port(args.port)
    url = f"http://127.0.0.1:{port}"
    print("=" * 68)
    print("  Hardware-Accelerated Cryptographic Co-Processor (AES-GCM / LFSR)")
    print(f"  Logisim Circuit : {BASE_DIR / 'hardware' / 'crypto_coprocessor.circ'}")
    print(f"  Dashboard URL   : {url}")
    print("  Press Ctrl+C to stop.")
    print("=" * 68)

    if not args.no_browser:
        threading.Thread(target=_open_browser_when_ready, args=(url,), daemon=True).start()

    uvicorn.run("src.server:app", host="127.0.0.1", port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
