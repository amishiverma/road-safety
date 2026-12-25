"""Tests for backend/app/services/pipeline.py in isolated temp storage and DB."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import database, schemas  # noqa: E402
from app.services import interventions, pipeline  # noqa: E402


def _write_tiny_mp4(dest: Path, fps: float = 10.0, num_frames: int = 30) -> Path:
    """Create a real 3-second synthetic MP4 video via OpenCV."""
    width, height = 160, 120
    writer = cv2.VideoWriter(
        str(dest),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    assert writer.isOpened(), f"Failed to create synthetic video at {dest}"
    try:
        for i in range(num_frames):
            frame = np.full((height, width, 3), (i * 7) % 255, dtype=np.uint8)
            writer.write(frame)
    finally:
        writer.release()
    return dest


@pytest.fixture()
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    storage_dir = tmp_path / "storage"
    (storage_dir / "uploads").mkdir(parents=True, exist_ok=True)
    (storage_dir / "outputs").mkdir(parents=True, exist_ok=True)
    db_file = tmp_path / "vega_test.db"

    monkeypatch.setenv("VEGA_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("VEGA_DB_PATH", str(db_file))
    monkeypatch.setenv("VEGA_PIPELINE_STUB_ONLY", "1")
    database.init_db()
    return {"storage": storage_dir, "db": db_file, "root": tmp_path}


def test_happy_path_synthetic_gps_fallback_and_schemas(
    isolated_env: dict[str, Path],
) -> None:
    video_path = _write_tiny_mp4(isolated_env["storage"] / "uploads" / "demo.mp4")
    job_id = "job_pipe_01"
    database.create_audit(job_id=job_id, title="NH-16 Curve Test", video_path=str(video_path))

    pipeline.run_audit_pipeline(
        job_id=job_id,
        title="NH-16 Curve Test",
        video_path=str(video_path),
        gps_path=None,
        assumed_speed_kmh=65.0,
    )

    audit = database.get_audit(job_id)
    assert audit is not None
    assert audit["status"] == "completed"
    assert audit["progress"] == 100
    assert audit["gps_source"] == "interpolated"
    assert audit["synthetic_gps_fallback"] is True

    annotated_mp4 = isolated_env["storage"] / "outputs" / f"{job_id}_annotated.mp4"
    assert annotated_mp4.is_file() and annotated_mp4.stat().st_size > 0

    blackspots = database.get_blackspots(job_id)
    assert len(blackspots) >= 1
    first_snap_url = blackspots[0]["snapshot_url"]
    assert first_snap_url is not None
    snap_filename = first_snap_url.rsplit("/", 1)[-1]
    snap_path = isolated_env["storage"] / "outputs" / snap_filename
    assert snap_path.is_file() and snap_path.stat().st_size > 0

    telemetry_model = schemas.TelemetryResponse(**audit)
    assert telemetry_model.job_id == job_id
    assert len(telemetry_model.timeline) == 3

    map_model = schemas.MapResponse(
        job_id=job_id,
        center=audit["center"],
        segments=audit["segments"],
        blackspots=blackspots,
    )
    assert len(map_model.blackspots) == len(blackspots)

    int_payload = interventions.recommend_interventions(job_id, blackspots)
    int_model = schemas.InterventionsResponse(**int_payload)
    assert int_model.total_estimated_cost_inr > 0


def test_curve_radius_none_normalizes_cleanly(
    isolated_env: dict[str, Path],
) -> None:
    raw_point = {
        "t_sec": 0,
        "lat": 20.2961,
        "lon": 85.8245,
        "actual_speed_kmh": 55.0,
        "posted_speed_kmh": 60.0,
        "safe_speed_kmh": 60.0,
        "curve_radius_m": None,
        "visibility_score": 85,
        "condition": "day",
        "cv_confidence": 0.9,
        "fallback_active": False,
        "synthetic_gps_fallback": False,
        "detections": ["speed_limit_60"],
        "risk_level": "SAFE",
    }

    normalized = pipeline._normalize_timeline_point(raw_point)
    assert normalized["curve_radius_m"] == 9999.0

    response = schemas.TelemetryResponse(
        job_id="job_norm",
        title="Normalization Check",
        video_url="/static/outputs/job_norm_annotated.mp4",
        gps_source="real",
        summary={
            "distance_km": 0.1,
            "duration_sec": 1,
            "avg_actual_speed_kmh": 55.0,
            "avg_safe_speed_kmh": 60.0,
            "critical_seconds": 0,
            "safety_score": 100,
            "fallback_triggered_pct": 0.0,
            "synthetic_gps_fallback": False,
        },
        timeline=[normalized],
    )
    assert response.timeline[0].curve_radius_m == 9999.0


def test_missing_and_corrupt_videos_fail_gracefully(
    isolated_env: dict[str, Path],
) -> None:
    # 1) Missing video file
    missing_id = "job_missing"
    database.create_audit(job_id=missing_id, title="Missing Video")
    pipeline.run_audit_pipeline(
        job_id=missing_id,
        title="Missing Video",
        video_path=str(isolated_env["storage"] / "uploads" / "does_not_exist.mp4"),
    )
    missing_row = database.get_audit(missing_id)
    assert missing_row is not None
    assert missing_row["status"] == "failed"
    assert missing_row["error"]

    # 2) 0-byte corrupt MP4 file
    corrupt_path = isolated_env["storage"] / "uploads" / "corrupt.mp4"
    corrupt_path.write_bytes(b"")
    corrupt_id = "job_corrupt"
    database.create_audit(job_id=corrupt_id, title="Corrupt Video")
    pipeline.run_audit_pipeline(
        job_id=corrupt_id,
        title="Corrupt Video",
        video_path=str(corrupt_path),
    )
    corrupt_row = database.get_audit(corrupt_id)
    assert corrupt_row is not None
    assert corrupt_row["status"] == "failed"
    assert corrupt_row["error"]
