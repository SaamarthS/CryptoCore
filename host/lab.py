"""Loopback-only processor workbench. Run with python -m host.lab."""
import subprocess
from pathlib import Path
from threading import BoundedSemaphore

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from integration.logisim import CIRCUITS, command
from integration.trace import STEPS, capture

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
slots = BoundedSemaphore(2)
projects = set(STEPS) | {"teaching_lab", "xor", "lfsr", "lfsr_batch"}


@app.middleware("http")
async def local_only(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin != str(request.base_url).rstrip("/"):
        return PlainTextResponse("Use the local workbench", status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.post("/trace/{name}")
def trace(name: str, values: dict):
    if name not in STEPS:
        raise HTTPException(404, "Unknown circuit")
    try:
        data = bytes.fromhex(values["data"])
        key = bytes.fromhex(values["key"])
        with slots:
            return capture(name, data, key)
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    except (OSError, RuntimeError) as exc:
        raise HTTPException(503, str(exc)) from exc


def project(name: str):
    if name not in projects:
        raise HTTPException(404, "Unknown project")
    return CIRCUITS / (name + ".circ")


@app.get("/circuits/{name}")
def download(name: str):
    path = project(name)
    return FileResponse(path, filename=path.name)


@app.post("/open/{name}")
def launch(name: str, request: Request):
    if request.headers.get("X-CryptoCore") != "lab":
        raise HTTPException(403, "Open from the lab")
    path = project(name)
    try:
        java, _, _, jar = command()
        subprocess.Popen([java, "-jar", jar, str(path)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, RuntimeError) as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"file": path.name}


app.mount("/", StaticFiles(directory=Path(__file__).resolve().parents[1] / "frontend/lab", html=True))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8510, access_log=False)
