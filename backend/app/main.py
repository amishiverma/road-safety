"""FastAPI entrypoint for the SurakshaTrace backend."""

from __future__ import annotations

import json
import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

_BACKEND_DIR = str(Path(__file__).resolve().parent.parent)
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app import database
from app.routes.audits import router as audits_router
from app.services import pipeline

logger = logging.getLogger(__name__)


def hydrate_presets() -> int:
    """Idempotently load valid pre-computed preset JSONs from storage/presets/ into SQLite."""
    presets_dir = pipeline.get_storage_dir() / "presets"
    if not presets_dir.is_dir():
        return 0

    hydrated = 0
    for json_path in sorted(presets_dir.glob("*.json")):
        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            if (
                isinstance(data, dict)
                and "job_id" in data
                and "summary" in data
                and "timeline" in data
            ):
                database.upsert_preset_audit(data)
                hydrated += 1
        except Exception as exc:
            logger.warning("Skipping preset hydration for %s: %s", json_path.name, exc)
    return hydrated


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initialize database schema and hydrate presets on startup."""
    database.init_db()
    hydrate_presets()
    yield


app = FastAPI(title="SurakshaTrace API", version="1.0.0", lifespan=lifespan)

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


app.include_router(audits_router)

try:
    from app.routes import geo as geo_routes

    if hasattr(geo_routes, "router"):
        geo_prefix = str(getattr(geo_routes.router, "prefix", ""))
        if geo_prefix.startswith("/api/v1"):
            app.include_router(geo_routes.router)
        else:
            app.include_router(geo_routes.router, prefix="/api/v1")
except Exception as exc:
    logger.warning("Geo routes not mounted (%s)", exc)