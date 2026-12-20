"""
FastAPI Backend Server for the Hardware-Accelerated Cryptographic Co-Processor.

Provides clean endpoints for:
  - Generating X25519 Public/Private Key Pairs + random Secret Passwords
  - Encrypting & sealing files/text using Recipient Public Key + Secret Password
  - Decrypting & verifying shared `.hcrypt` files using Private Key + Secret Password
  - Interactive Hardware FSM stepping & Logisim `.circ` inspection
"""

from __future__ import annotations

import base64
import mimetypes
import secrets
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from src.asym_keys import generate_keypair
from src.circ_generator import extract_full_netlist
from src.crypto_host import ContainerFormatError, CryptoHost, TamperError, inspect_container_version
from src.hardware_sim import CryptoCoProcessor, load_circ_metadata

BASE_DIR = Path(__file__).resolve().parent.parent
UI_DIR = BASE_DIR / "ui"
SAMPLES_DIR = BASE_DIR / "samples"
CIRC_PATH = BASE_DIR / "hardware" / "crypto_coprocessor.circ"

app = FastAPI(title="Hardware-Accelerated Cryptographic Co-Processor", version="2.0.0")


@app.middleware("http")
async def disable_static_cache(request: Request, call_next):
    response = await call_next(request)
    if request.url.path in ("/", "/index.html", "/styles.css", "/app.js"):
        response.headers["Cache-Control"] = "no-store, max-age=0"
    return response

_metadata = load_circ_metadata(CIRC_PATH)
_host = CryptoHost(coprocessor=CryptoCoProcessor(metadata=_metadata))
_interactive_hw = CryptoCoProcessor(metadata=_metadata)
_interactive_loaded = False


def _is_previewable_text(data: bytes, filename: str) -> bool:
    ext = Path(filename).suffix.lower()
    if ext in {".txt", ".md", ".json", ".csv", ".log", ".py", ".c", ".h", ".xml", ".html"}:
        return True
    try:
        sample = data[:1024].decode("utf-8")
        return all(ch.isprintable() or ch in "\r\n\t" for ch in sample)
    except UnicodeDecodeError:
        return False


def _is_image_file(filename: str, data: bytes) -> bool:
    ext = Path(filename).suffix.lower()
    if ext in {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}:
        return True
    return data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")


def _build_preview(data: bytes, filename: str) -> Dict[str, Any]:
    mime, _ = mimetypes.guess_type(filename)
    if _is_image_file(filename, data):
        b64 = base64.b64encode(data).decode("ascii")
        return {
            "kind": "image",
            "mime": mime or "image/png",
            "data_url": f"data:{mime or 'image/png'};base64,{b64}",
        }
    if _is_previewable_text(data, filename):
        text = data[:16384].decode("utf-8", errors="replace")
        return {
            "kind": "text",
            "mime": mime or "text/plain",
            "text": text,
            "truncated": len(data) > 16384,
        }
    return {
        "kind": "binary",
        "mime": mime or "application/octet-stream",
        "hex_head": data[:128].hex().upper(),
    }


def _generate_secret_password() -> str:
    groups = [secrets.token_hex(2).upper() for _ in range(3)]
    return f"HW-{'-'.join(groups)}"


@app.get("/api/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "circ_loaded": True,
        "circuits": _metadata.circuits,
        "component_counts": _metadata.component_counts,
        "wire_counts": _metadata.wire_counts,
        "lfsr_tap_mask": f"0x{_metadata.lfsr_tap_mask:08X}",
        "bit_rotate_left": _metadata.bit_rotate_left,
        "sbox_entries": len(_metadata.sbox_rom),
    }


@app.get("/api/keys/generate")
def api_generate_keys() -> Dict[str, str]:
    pub, priv = generate_keypair()
    return {
        "public_key": pub,
        "private_key": priv,
        "suggested_password": _generate_secret_password(),
    }


@app.get("/api/circuit/info")
def circuit_info() -> Dict[str, Any]:
    return {
        "circ_path": "hardware/crypto_coprocessor.circ",
        "circuits": _metadata.circuits,
        "component_counts": _metadata.component_counts,
        "wire_counts": _metadata.wire_counts,
        "lfsr_polynomial": "x^32 + x^22 + x^2 + x + 1",
        "lfsr_tap_mask": f"0x{_metadata.lfsr_tap_mask:08X}",
        "bit_rotate_left": _metadata.bit_rotate_left,
        "sbox_rom_hex": [f"{b:02X}" for b in _metadata.sbox_rom],
    }


@app.get("/api/circuit/netlist")
def circuit_netlist() -> Dict[str, Any]:
    return {"circuits": extract_full_netlist(CIRC_PATH)}


@app.get("/api/circuit/download")
def download_circ() -> FileResponse:
    if not CIRC_PATH.exists():
        load_circ_metadata(CIRC_PATH)
    return FileResponse(path=CIRC_PATH, filename="crypto_coprocessor.circ", media_type="application/xml")


@app.get("/api/samples/{name}")
def get_sample(name: str) -> Dict[str, Any]:
    safe_name = Path(name).name
    target = SAMPLES_DIR / safe_name
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail="Sample not found")
    data = target.read_bytes()
    return {
        "filename": safe_name,
        "size": len(data),
        "data_b64": base64.b64encode(data).decode("ascii"),
        "preview": _build_preview(data, safe_name),
    }


@app.post("/api/encrypt")
async def encrypt_endpoint(
    secret: Optional[str] = Form(None),
    auto_generate_secret: bool = Form(False),
    public_key: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    raw_text: Optional[str] = Form(None),
    filename: Optional[str] = Form(None),
) -> Dict[str, Any]:
    if auto_generate_secret or not secret or not secret.strip():
        used_secret = _generate_secret_password()
    else:
        used_secret = secret.strip()

    if file is not None:
        raw_bytes = await file.read()
        used_name = file.filename or "upload.bin"
    elif raw_text is not None:
        raw_bytes = raw_text.encode("utf-8")
        used_name = filename or "message.txt"
    else:
        raise HTTPException(status_code=400, detail="Provide either a file or text payload.")

    try:
        if public_key and public_key.strip():
            res = _host.encrypt_shared(
                raw_bytes,
                recipient_public_key=public_key.strip(),
                password=used_secret,
                filename=used_name,
            )
        else:
            res = _host.encrypt_bytes(raw_bytes, secret=used_secret, filename=used_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    container_bytes = res.pop("container_bytes")
    return {
        **res,
        "generated_secret": used_secret,
        "encrypted_filename": f"{used_name}.hcrypt",
        "container_b64": base64.b64encode(container_bytes).decode("ascii"),
        "original_preview": _build_preview(raw_bytes, used_name),
    }


@app.post("/api/decrypt")
async def decrypt_endpoint(
    secret: str = Form(...),
    private_key: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
    container_b64: Optional[str] = Form(None),
) -> JSONResponse:
    if not secret.strip():
        raise HTTPException(status_code=400, detail="Secret key / password cannot be empty.")

    if file is not None:
        container_bytes = await file.read()
    elif container_b64 is not None:
        try:
            container_bytes = base64.b64decode(container_b64)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid base64 container payload.") from exc
    else:
        raise HTTPException(status_code=400, detail="Provide an .hcrypt file or container payload.")

    try:
        version = inspect_container_version(container_bytes)
        if version == "v2":
            if not private_key or not private_key.strip():
                return JSONResponse(
                    status_code=400,
                    content={
                        "error_type": "PRIVATE_KEY_REQUIRED",
                        "tag_verified": False,
                        "detail": "This shared file requires the recipient's Private Key (PRIV-...) and Secret Password.",
                    },
                )
            res = _host.decrypt_shared(
                container_bytes,
                recipient_private_key=private_key.strip(),
                password=secret.strip(),
            )
        else:
            res = _host.decrypt_bytes(container_bytes, secret=secret.strip())
    except TamperError as exc:
        return JSONResponse(
            status_code=422,
            content={
                "error_type": "TAMPER_DETECTED",
                "tag_verified": False,
                "detail": str(exc),
            },
        )
    except (ContainerFormatError, ValueError) as exc:
        return JSONResponse(
            status_code=400,
            content={
                "error_type": "FORMAT_OR_KEY_ERROR",
                "tag_verified": False,
                "detail": str(exc),
            },
        )

    restored_bytes = res.pop("restored_bytes")
    return JSONResponse(
        status_code=200,
        content={
            **res,
            "restored_b64": base64.b64encode(restored_bytes).decode("ascii"),
            "restored_preview": _build_preview(restored_bytes, res["filename"]),
        },
    )


class SimLoadRequest(BaseModel):
    key_hex: str = "00112233445566778899AABBCCDDEEFF"
    nonce_hex: str = "A1B2C3D4E5F60708090A0B0C"
    counter: int = 2
    plaintext_hex: str = "48656C6C6F2048617264776172652101"


@app.post("/api/hw/load")
def hw_load(req: SimLoadRequest) -> Dict[str, Any]:
    global _interactive_loaded
    try:
        key = bytes.fromhex(req.key_hex.replace(" ", ""))
        nonce = bytes.fromhex(req.nonce_hex.replace(" ", ""))
        pt = bytes.fromhex(req.plaintext_hex.replace(" ", ""))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Inputs must be valid hexadecimal.") from exc

    if len(key) != 16 or len(nonce) != 12 or len(pt) != 16:
        raise HTTPException(status_code=400, detail="Expected 16B key, 12B nonce, and 16B payload.")

    ctr_block = nonce + req.counter.to_bytes(4, "big")
    _interactive_hw.load_inputs(key, ctr_block, pt)
    _interactive_loaded = True
    snap = _interactive_hw.snapshot().to_dict()
    snap["loaded"] = True
    return snap


@app.post("/api/hw/step")
def hw_step(cycles: int = 1) -> Dict[str, Any]:
    if not _interactive_loaded:
        hw_load(SimLoadRequest())
    steps = []
    for _ in range(max(1, min(cycles, 16))):
        snap = _interactive_hw.step_clock().to_dict()
        steps.append(snap)
        if _interactive_hw.done:
            break
    return {"latest": steps[-1], "steps": steps}


@app.post("/api/hw/reset")
def hw_reset() -> Dict[str, Any]:
    global _interactive_loaded
    _interactive_hw.reset()
    _interactive_loaded = False
    return _interactive_hw.snapshot().to_dict()


app.mount("/", StaticFiles(directory=str(UI_DIR), html=True), name="ui")
