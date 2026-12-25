"""FastAPI entrypoint for the Vega-Audit backend."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="Vega-Audit API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

STORAGE_DIR = Path(__file__).resolve().parent.parent / "storage"
(STORAGE_DIR / "uploads").mkdir(parents=True, exist_ok=True)
(STORAGE_DIR / "outputs").mkdir(parents=True, exist_ok=True)
(STORAGE_DIR / "presets").mkdir(parents=True, exist_ok=True)

app.mount("/static", StaticFiles(directory=str(STORAGE_DIR)), name="static")


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness check endpoint."""
    return {"status": "ok"}


try:
    from app.routes import audits

    if hasattr(audits, "router"):
        app.include_router(audits.router)
except ImportError:
    pass

try:
    from app.routes import geo

    if hasattr(geo, "router"):
        app.include_router(geo.router)
except ImportError:
    pass
