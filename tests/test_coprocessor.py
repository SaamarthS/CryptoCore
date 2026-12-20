"""Comprehensive test suite for the Hardware-Accelerated Cryptographic Co-Processor."""

from __future__ import annotations

import base64
import socket
import threading
import time
import unittest
from pathlib import Path

import requests
import uvicorn

from src.asym_keys import generate_keypair, x25519_raw
from src.circ_generator import AES_SBOX, extract_full_netlist, save_circ_file
from src.crypto_host import CryptoHost, TamperError, compute_ghash, gf128_mul, pkcs7_pad, pkcs7_unpad
from src.hardware_sim import CryptoCoProcessor, FSMState, load_circ_metadata
from src.server import app

ROOT = Path(__file__).resolve().parent.parent


class TestLogisimHardware(unittest.TestCase):
    def test_circ_xml_parsing(self) -> None:
        circ_path = save_circ_file(ROOT / "hardware" / "crypto_coprocessor.circ")
        meta = load_circ_metadata(circ_path)
        self.assertEqual(
            meta.circuits,
            ["SPN_SBox_Permute", "LFSR_Keystream_32", "FSM_Controller", "main"],
        )
        self.assertEqual(meta.sbox_rom, AES_SBOX)
        self.assertEqual(meta.lfsr_tap_mask, 0x80200003)
        self.assertEqual(meta.bit_rotate_left, 3)

        # Verify every wire in every circuit is strictly orthogonal (Logisim rule)
        netlist = extract_full_netlist(circ_path)
        for cname, data in netlist.items():
            self.assertGreater(len(data["components"]), 0, cname)
            self.assertGreater(len(data["wires"]), 0, cname)
            for w in data["wires"]:
                self.assertTrue(
                    w["x1"] == w["x2"] or w["y1"] == w["y2"],
                    f"Non-orthogonal wire in {cname}: {w}",
                )

    def test_fsm_eight_cycle_block_and_symmetry(self) -> None:
        hw = CryptoCoProcessor()
        key = bytes.fromhex("00112233445566778899AABBCCDDEEFF")
        ctr = bytes.fromhex("A1B2C3D4E5F60708090A0B0C00000002")
        pt = b"HardwareAccel128"

        ct, ks1, cycles1, trace = hw.run_block(key, ctr, pt, capture_trace=True)
        self.assertEqual(cycles1, 8)
        self.assertEqual(len(trace), 8)
        self.assertEqual(trace[0].fsm_state, "LOAD")
        self.assertEqual(trace[-1].fsm_state_code, int(FSMState.DONE))
        self.assertTrue(trace[-1].done)
        self.assertNotEqual(ct, pt)

        # Running the same counter block with ciphertext restores plaintext
        restored, ks2, cycles2, _ = hw.run_block(key, ctr, ct)
        self.assertEqual(cycles2, 8)
        self.assertEqual(ks1, ks2)
        self.assertEqual(restored, pt)

        # Fast-path must match cycle-by-cycle trace bit-for-bit
        ct_fast, ks_fast, c_fast, _ = hw.run_block(key, ctr, pt, capture_trace=False)
        self.assertEqual(c_fast, 8)
        self.assertEqual(ct_fast, ct)
        self.assertEqual(ks_fast, ks1)

    def test_shoup_ghash_matches_reference_gf128(self) -> None:
        h = bytes.fromhex("66E94BD4EF8A2C3B884CFA59CA342B2E")
        aad = b"HEADER_AAD_TEST_12345"
        ct = b"CIPHERTEXT_BLOCK_1234567890"
        fast_tag = compute_ghash(h, aad, ct)

        # Reference bit-by-bit GHASH
        h_int = int.from_bytes(h, "big")
        y = 0
        for buf in (aad, ct):
            rem = len(buf) % 16
            if rem:
                buf += b"\x00" * (16 - rem)
            for off in range(0, len(buf), 16):
                y = gf128_mul(y ^ int.from_bytes(buf[off : off + 16], "big"), h_int)
        y = gf128_mul(y ^ (((len(aad) * 8) << 64) | (len(ct) * 8)), h_int)
        self.assertEqual(fast_tag, y.to_bytes(16, "big"))


class TestCryptoHost(unittest.TestCase):
    def setUp(self) -> None:
        self.host = CryptoHost()

    def test_pkcs7_padding_boundaries(self) -> None:
        for size in (0, 1, 15, 16, 17, 32):
            raw = bytes(range(size))
            blocks, pad_len = pkcs7_pad(raw)
            self.assertTrue(1 <= pad_len <= 16)
            self.assertEqual(sum(len(b) for b in blocks), size + pad_len)
            unpadded, stripped = pkcs7_unpad(b"".join(blocks))
            self.assertEqual(unpadded, raw)
            self.assertEqual(stripped, pad_len)

    def test_roundtrip_text_and_hex_key(self) -> None:
        msg = b"Confidential hardware-accelerated payload across multiple 16B blocks!"
        enc = self.host.encrypt_bytes(msg, secret="hex:00112233445566778899AABBCCDDEEFF", filename="secret.txt")
        dec = self.host.decrypt_bytes(enc["container_bytes"], secret="hex:00112233445566778899AABBCCDDEEFF")
        self.assertTrue(dec["tag_verified"])
        self.assertEqual(dec["filename"], "secret.txt")
        self.assertEqual(dec["restored_bytes"], msg)

    def test_roundtrip_png_image(self) -> None:
        png_path = ROOT / "samples" / "hardware_chip_diagram.png"
        raw_png = png_path.read_bytes()
        enc = self.host.encrypt_bytes(raw_png, secret="ImagePassphrase#2026", filename=png_path.name)
        dec = self.host.decrypt_bytes(enc["container_bytes"], secret="ImagePassphrase#2026")
        self.assertEqual(dec["restored_bytes"], raw_png)
        self.assertEqual(dec["filename"], png_path.name)

    def test_tamper_detection_ciphertext_and_tag(self) -> None:
        enc = self.host.encrypt_bytes(b"Tamper-proof data block", secret="StrongKey")
        container = bytearray(enc["container_bytes"])

        # Corrupt 1 bit inside ciphertext
        tampered_ct = bytearray(container)
        tampered_ct[-20] ^= 0x01
        with self.assertRaises(TamperError):
            self.host.decrypt_bytes(bytes(tampered_ct), secret="StrongKey")

        # Corrupt 1 bit inside auth tag
        tampered_tag = bytearray(container)
        tampered_tag[-1] ^= 0x80
        with self.assertRaises(TamperError):
            self.host.decrypt_bytes(bytes(tampered_tag), secret="StrongKey")

        # Wrong passphrase must also fail tag check
        with self.assertRaises(TamperError):
            self.host.decrypt_bytes(bytes(container), secret="WrongKey")

    def test_x25519_rfc7748_vector_and_shared_encryption(self) -> None:
        # RFC 7748 Section 6.1 test vector
        alice_priv = bytes.fromhex("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
        bob_pub = bytes.fromhex("de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f")
        expected_ss = bytes.fromhex("4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742")
        self.assertEqual(x25519_raw(alice_priv, bob_pub), expected_ss)

        pub_a, priv_a = generate_keypair()
        _, priv_wrong = generate_keypair()
        png_bytes = (ROOT / "samples" / "hardware_chip_diagram.png").read_bytes()

        enc = self.host.encrypt_shared(
            png_bytes,
            recipient_public_key=pub_a,
            password="SharePassword#99",
            filename="hardware_chip_diagram.png",
        )
        # Correct Private Key + Password succeeds
        dec = self.host.decrypt_shared(
            enc["container_bytes"],
            recipient_private_key=priv_a,
            password="SharePassword#99",
        )
        self.assertEqual(dec["restored_bytes"], png_bytes)

        # Wrong Private Key rejected
        with self.assertRaises(TamperError):
            self.host.decrypt_shared(enc["container_bytes"], recipient_private_key=priv_wrong, password="SharePassword#99")

        # Wrong Password rejected
        with self.assertRaises(TamperError):
            self.host.decrypt_shared(enc["container_bytes"], recipient_private_key=priv_a, password="WrongPassword")


class TestAPIServer(unittest.TestCase):
    server: uvicorn.Server
    thread: threading.Thread
    base_url: str

    @classmethod
    def setUpClass(cls) -> None:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        cls.base_url = f"http://127.0.0.1:{port}"
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error")
        cls.server = uvicorn.Server(config)
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(50):
            try:
                r = requests.get(f"{cls.base_url}/api/health", timeout=0.5)
                if r.status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=3)

    def test_api_health_and_circuit(self) -> None:
        r = requests.get(f"{self.base_url}/api/health", timeout=5)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["circ_loaded"])
        self.assertEqual(body["sbox_entries"], 256)

    def test_api_encrypt_decrypt_and_tamper(self) -> None:
        enc_resp = requests.post(
            f"{self.base_url}/api/encrypt",
            data={"secret": "ApiTestKey", "raw_text": "Hello Co-Processor!", "filename": "hello.txt"},
            timeout=5,
        )
        self.assertEqual(enc_resp.status_code, 200)
        enc_data = enc_resp.json()
        container_b64 = enc_data["container_b64"]

        dec_resp = requests.post(
            f"{self.base_url}/api/decrypt",
            data={"secret": "ApiTestKey", "container_b64": container_b64},
            timeout=5,
        )
        self.assertEqual(dec_resp.status_code, 200)
        self.assertEqual(base64.b64decode(dec_resp.json()["restored_b64"]), b"Hello Co-Processor!")

        # Tamper 1 byte and expect 422 TAMPER_DETECTED
        raw = bytearray(base64.b64decode(container_b64))
        raw[-18] ^= 0x04
        tamper_resp = requests.post(
            f"{self.base_url}/api/decrypt",
            data={"secret": "ApiTestKey", "container_b64": base64.b64encode(bytes(raw)).decode("ascii")},
            timeout=5,
        )
        self.assertEqual(tamper_resp.status_code, 422)
        self.assertEqual(tamper_resp.json()["error_type"], "TAMPER_DETECTED")

    def test_api_shared_public_private_flow(self) -> None:
        k_resp = requests.get(f"{self.base_url}/api/keys/generate", timeout=5)
        self.assertEqual(k_resp.status_code, 200)
        keys = k_resp.json()
        other_keys = requests.get(f"{self.base_url}/api/keys/generate", timeout=5).json()

        enc_resp = requests.post(
            f"{self.base_url}/api/encrypt",
            data={
                "public_key": keys["public_key"],
                "secret": keys["suggested_password"],
                "raw_text": "Shared via X25519 + HW Co-Processor",
                "filename": "shared.txt",
            },
            timeout=5,
        )
        self.assertEqual(enc_resp.status_code, 200)
        c_b64 = enc_resp.json()["container_b64"]

        # Reject wrong private key
        bad_priv = requests.post(
            f"{self.base_url}/api/decrypt",
            data={
                "private_key": other_keys["private_key"],
                "secret": keys["suggested_password"],
                "container_b64": c_b64,
            },
            timeout=5,
        )
        self.assertEqual(bad_priv.status_code, 422)

        # Accept matching private key + password
        ok_dec = requests.post(
            f"{self.base_url}/api/decrypt",
            data={
                "private_key": keys["private_key"],
                "secret": keys["suggested_password"],
                "container_b64": c_b64,
            },
            timeout=5,
        )
        self.assertEqual(ok_dec.status_code, 200)
        self.assertEqual(base64.b64decode(ok_dec.json()["restored_b64"]), b"Shared via X25519 + HW Co-Processor")

    def test_api_separate_secret_per_encryption_and_netlist(self) -> None:
        net_resp = requests.get(f"{self.base_url}/api/circuit/netlist", timeout=5)
        self.assertEqual(net_resp.status_code, 200)
        circuits = net_resp.json()["circuits"]
        self.assertIn("main", circuits)
        self.assertIn("FSM_Controller", circuits)
        self.assertIn("LFSR_Keystream_32", circuits)
        self.assertIn("SPN_SBox_Permute", circuits)

        keys = requests.get(f"{self.base_url}/api/keys/generate", timeout=5).json()
        e1 = requests.post(
            f"{self.base_url}/api/encrypt",
            data={"public_key": keys["public_key"], "auto_generate_secret": "true", "raw_text": "File 1"},
            timeout=5,
        ).json()
        e2 = requests.post(
            f"{self.base_url}/api/encrypt",
            data={"public_key": keys["public_key"], "auto_generate_secret": "true", "raw_text": "File 2"},
            timeout=5,
        ).json()
        self.assertNotEqual(e1["generated_secret"], e2["generated_secret"])

        # Unlocking File 1 with File 2's secret must fail
        cross = requests.post(
            f"{self.base_url}/api/decrypt",
            data={
                "private_key": keys["private_key"],
                "secret": e2["generated_secret"],
                "container_b64": e1["container_b64"],
            },
            timeout=5,
        )
        self.assertEqual(cross.status_code, 422)

    def test_api_hw_stepper(self) -> None:
        r_load = requests.post(f"{self.base_url}/api/hw/load", json={}, timeout=5)
        self.assertEqual(r_load.status_code, 200)
        r_step = requests.post(f"{self.base_url}/api/hw/step?cycles=8", timeout=5)
        self.assertEqual(r_step.status_code, 200)
        self.assertTrue(r_step.json()["latest"]["done"])
        self.assertEqual(r_step.json()["latest"]["cycle"], 8)


if __name__ == "__main__":
    unittest.main()
