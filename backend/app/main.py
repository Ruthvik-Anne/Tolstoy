from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.privacy_routes import router as privacy_router
from app.api.routes import router as api_router
from app.privacy.telemetry import record_app_start


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    record_app_start()  # does nothing unless telemetry was turned on
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Tolstoy",
    description="Open-source, provider-agnostic, local-first web novel writing app",
    version="0.1.0",
)

# The API has no login, so only answer requests addressed to this machine. This stops a
# web page from reaching it through DNS rebinding. To serve a LAN or Tailscale name, set
# TOLSTOY_ALLOWED_HOSTS="localhost,127.0.0.1,my-host" (and put your own auth in front).
ALLOWED_HOSTS = [
    h.strip()
    for h in os.environ.get("TOLSTOY_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")
    if h.strip()
]
app.add_middleware(TrustedHostMiddleware, allowed_hosts=ALLOWED_HOSTS)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
app.include_router(privacy_router)

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        candidate = (FRONTEND_DIST / full_path).resolve()
        # Never serve anything outside the build folder (e.g. "..%2F" sequences).
        if full_path and candidate.is_relative_to(FRONTEND_DIST) and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
