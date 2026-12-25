"""Tests for backend/app/database.py using isolated temporary SQLite DBs."""

from __future__ import annotations

import sys
import threading
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import database, schemas  # noqa: E402


@pytest.fixture()
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    db_file = tmp_path / "test_vega_audit.db"
    monkeypatch.setenv("VEGA_DB_PATH", str(db_file))
    database.init_db()
    return db_file


def _sample_results() -> dict:
    return {
        "video_url": "/static/outputs/job_1_annotated.mp4",
        "gps_source": "real",
        "synthetic_gps_fallback": False,
        "summary": {
            "distance_km": 1.4,
            "duration_sec": 3,
            "avg_actual_speed_kmh": 62.0,
            "avg_safe_speed_kmh": 48.0,
            "critical_seconds": 1,
            "safety_score": 74,
            "fallback_triggered_pct": 0.0,
            "synthetic_gps_fallback": False,
        },
        "timeline": [
            {
                "t_sec": 0,
                "lat": 20.2961,
                "lon": 85.8245,
                "actual_speed_kmh": 50.0,
                "posted_speed_kmh": 50.0,
                "safe_speed_kmh": 50.0,
                "curve_radius_m": 400.0,
                "visibility_score": 88,
                "condition": "day",
                "cv_confidence": 0.92,
                "fallback_active": False,
                "synthetic_gps_fallback": False,
                "detections": ["speed_limit_50"],
                "risk_level": "SAFE",
            },
            {
                "t_sec": 1,
                "lat": 20.2970,
                "lon": 85.8255,
                "actual_speed_kmh": 72.0,
                "posted_speed_kmh": 50.0,
                "safe_speed_kmh": 42.0,
                "curve_radius_m": 120.0,
                "visibility_score": 78,
                "condition": "day",
                "cv_confidence": 0.89,
                "fallback_active": False,
                "synthetic_gps_fallback": False,
                "detections": ["sharp_curve"],
                "risk_level": "CRITICAL",
            },
        ],
        "segments": [
            {
                "coords": [[20.2961, 85.8245], [20.2970, 85.8255]],
                "risk_level": "CRITICAL",
                "t_sec": 1,
            }
        ],
        "center": [20.2965, 85.8250],
        "blackspots": [
            {
                "blackspot_id": "bs_002",
                "lat": 20.2975,
                "lon": 85.8260,
                "start_sec": 12,
                "end_sec": 18,
                "peak_speed_excess_kmh": 15.0,
                "primary_cause": "Poor Visibility",
                "severity": "HIGH",
                "description": "Low contrast near junction.",
                "snapshot_url": None,
            },
            {
                "blackspot_id": "bs_001",
                "lat": 20.2970,
                "lon": 85.8255,
                "start_sec": 1,
                "end_sec": 4,
                "peak_speed_excess_kmh": 30.0,
                "primary_cause": "Sharp Curve Overspeed",
                "severity": "CRITICAL",
                "description": "Exceeds safe curve speed by 30 km/h.",
                "snapshot_url": "/static/outputs/job_1_bs_001.jpg",
            },
        ],
    }


def test_missing_audit_returns_none_and_empty_blackspots(temp_db: Path) -> None:
    assert database.get_audit("nonexistent") is None
    assert database.get_blackspots("nonexistent") == []


def test_full_lifecycle_and_schema_validation(temp_db: Path) -> None:
    job_id = "audit_001"
    database.create_audit(
        job_id=job_id,
        title="NH-16 Test Corridor",
        video_path="/tmp/in.mp4",
        gps_path="/tmp/gps.csv",
        corridor_id="nh16",
        assumed_speed_kmh=65.0,
    )

    queued = database.get_audit(job_id)
    assert queued is not None
    status_model = schemas.JobStatusResponse(**queued)
    assert status_model.status == "queued"
    assert status_model.progress == 0

    database.update_audit_status(
        job_id=job_id,
        status="processing",
        progress=55,
        current_step="Running CV detector",
    )
    processing = database.get_audit(job_id)
    assert processing is not None
    assert schemas.JobStatusResponse(**processing).progress == 55

    results = _sample_results()
    database.save_audit_results(job_id=job_id, **results)
    database.update_audit_status(
        job_id=job_id,
        status="completed",
        progress=100,
        current_step="Audit Complete",
    )

    completed = database.get_audit(job_id)
    assert completed is not None
    assert schemas.JobStatusResponse(**completed).status == "completed"

    telemetry_model = schemas.TelemetryResponse(**completed)
    assert telemetry_model.job_id == job_id
    assert len(telemetry_model.timeline) == 2

    blackspots = database.get_blackspots(job_id)
    assert [b["blackspot_id"] for b in blackspots] == ["bs_001", "bs_002"]

    map_model = schemas.MapResponse(
        job_id=job_id,
        center=completed["center"],
        segments=completed["segments"],
        blackspots=blackspots,
    )
    assert len(map_model.blackspots) == 2


def test_idempotent_save_and_preset_upsert_no_duplicate_blackspots(temp_db: Path) -> None:
    job_id = "audit_idem"
    database.create_audit(job_id=job_id, title="Idempotency Check")
    results = _sample_results()

    database.save_audit_results(job_id=job_id, **results)
    database.save_audit_results(job_id=job_id, **results)
    assert len(database.get_blackspots(job_id)) == 2

    preset_payload = {
        "job_id": "preset_rain_01",
        "title": "Rainy Night Corridor",
        **results,
        "gps_source": "interpolated",
        "summary": {**results["summary"], "synthetic_gps_fallback": True},
    }
    del preset_payload["synthetic_gps_fallback"]

    database.upsert_preset_audit(preset_payload)
    database.upsert_preset_audit(preset_payload)

    preset_row = database.get_audit("preset_rain_01")
    assert preset_row is not None
    assert preset_row["status"] == "completed"
    assert preset_row["progress"] == 100
    assert preset_row["synthetic_gps_fallback"] is True
    assert preset_row["gps_source"] == "interpolated"
    assert len(database.get_blackspots("preset_rain_01")) == 2


def test_concurrent_reads_and_writes_no_locked_errors(temp_db: Path) -> None:
    job_id = "audit_concurrent"
    database.create_audit(job_id=job_id, title="Concurrency Stress")

    errors: list[BaseException] = []

    def writer() -> None:
        try:
            for pct in range(1, 31):
                database.update_audit_status(
                    job_id=job_id,
                    status="processing",
                    progress=pct,
                    current_step=f"Step {pct}",
                )
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    def reader() -> None:
        try:
            for _ in range(30):
                row = database.get_audit(job_id)
                assert row is not None
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)

    threads = [
        threading.Thread(target=writer),
        threading.Thread(target=writer),
        threading.Thread(target=reader),
        threading.Thread(target=reader),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
