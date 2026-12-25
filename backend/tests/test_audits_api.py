"""API integration tests for backend/app/routes/audits.py and main.py lifespan."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import database, schemas  # noqa: E402
from app.main import app  # noqa: E402


def _write_tiny_mp4(dest: Path, fps: float = 10.0, num_frames: int = 30) -> Path:
    width, height = 160, 120
    writer = cv2.VideoWriter(
        str(dest),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    assert writer.isOpened()
    try:
        for i in range(num_frames):
            frame = np.full((height, width, 3), (i * 8) % 255, dtype=np.uint8)
            writer.write(frame)
    finally:
        writer.release()
    return dest


@pytest.fixture()
def isolated_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    storage_dir = tmp_path / "storage"
    (storage_dir / "uploads").mkdir(parents=True, exist_ok=True)
    (storage_dir / "outputs").mkdir(parents=True, exist_ok=True)
    (storage_dir / "presets").mkdir(parents=True, exist_ok=True)
    db_file = tmp_path / "api_test.db"

    monkeypatch.setenv("VEGA_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("VEGA_DB_PATH", str(db_file))
    monkeypatch.setenv("VEGA_PIPELINE_STUB_ONLY", "1")
    return {"storage": storage_dir, "presets": storage_dir / "presets", "db": db_file}


def _sample_preset_payload(job_id: str = "preset_day_01") -> dict:
    return {
        "job_id": job_id,
        "title": "NH-16 Daylight Preset",
        "condition": "day_rural",
        "thumbnail_url": f"/static/presets/{job_id}_thumb.jpg",
        "video_url": f"/static/presets/{job_id}.mp4",
        "gps_source": "real",
        "summary": {
            "distance_km": 2.4,
            "duration_sec": 2,
            "avg_actual_speed_kmh": 58.0,
            "avg_safe_speed_kmh": 50.0,
            "critical_seconds": 1,
            "safety_score": 76,
            "fallback_triggered_pct": 0.0,
            "synthetic_gps_fallback": False,
        },
        "timeline": [
            {
                "t_sec": 0,
                "lat": 20.2961,
                "lon": 85.8245,
                "actual_speed_kmh": 50.0,
                "posted_speed_kmh": 60.0,
                "safe_speed_kmh": 60.0,
                "curve_radius_m": 500.0,
                "visibility_score": 88,
                "condition": "day",
                "cv_confidence": 0.91,
                "fallback_active": False,
                "synthetic_gps_fallback": False,
                "detections": [],
                "risk_level": "SAFE",
            },
            {
                "t_sec": 1,
                "lat": 20.2971,
                "lon": 85.8255,
                "actual_speed_kmh": 72.0,
                "posted_speed_kmh": 60.0,
                "safe_speed_kmh": 45.0,
                "curve_radius_m": 110.0,
                "visibility_score": 84,
                "condition": "day",
                "cv_confidence": 0.87,
                "fallback_active": False,
                "synthetic_gps_fallback": False,
                "detections": ["sharp_curve"],
                "risk_level": "CRITICAL",
            },
        ],
        "segments": [
            {
                "coords": [[20.2961, 85.8245], [20.2971, 85.8255]],
                "risk_level": "CRITICAL",
                "t_sec": 1,
            }
        ],
        "center": [20.2966, 85.8250],
        "blackspots": [
            {
                "blackspot_id": "bs_01",
                "lat": 20.2971,
                "lon": 85.8255,
                "start_sec": 1,
                "end_sec": 1,
                "peak_speed_excess_kmh": 27.0,
                "primary_cause": "SHARP_CURVE_OVERSPEED",
                "severity": "CRITICAL",
                "description": "Sharp curve overspeed.",
                "snapshot_url": None,
            }
        ],
    }


def test_health_empty_presets_and_benchmarks(isolated_storage: dict[str, Path]) -> None:
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ok"}

        presets_resp = client.get("/api/v1/presets")
        assert presets_resp.status_code == 200
        assert presets_resp.json() == []

        bench_resp = client.get("/api/v1/benchmarks")
        assert bench_resp.status_code == 200
        bench_model = schemas.BenchmarksResponse(**bench_resp.json())
        assert len(bench_model.conditions) == 3
        assert all("0.45" in c.fallback_activation_condition for c in bench_model.conditions)


def test_preset_hydration_skips_malformed_json(isolated_storage: dict[str, Path]) -> None:
    presets_dir = isolated_storage["presets"]
    valid_payload = _sample_preset_payload("preset_valid_01")
    (presets_dir / "preset_valid_01.json").write_text(
        json.dumps(valid_payload), encoding="utf-8"
    )
    (presets_dir / "broken.json").write_text("{not valid json", encoding="utf-8")

    with TestClient(app) as client:
        presets_resp = client.get("/api/v1/presets")
        assert presets_resp.status_code == 200
        cards = [schemas.PresetCard(**c) for c in presets_resp.json()]
        assert [c.job_id for c in cards] == ["preset_valid_01"]

        tel = client.get("/api/v1/audits/preset_valid_01/telemetry")
        assert tel.status_code == 200
        assert schemas.TelemetryResponse(**tel.json()).job_id == "preset_valid_01"

        interv = client.get("/api/v1/audits/preset_valid_01/interventions")
        assert interv.status_code == 200
        assert schemas.InterventionsResponse(**interv.json()).total_estimated_cost_inr == 18000

        export = client.get("/api/v1/audits/preset_valid_01/export")
        assert export.status_code == 200
        assert "attachment;" in export.headers.get("content-disposition", "")
        assert schemas.ExportAuditResponse(**export.json()).job_id == "preset_valid_01"


def test_full_upload_e2e_no_gps_and_empty_gps_filename(
    isolated_storage: dict[str, Path], tmp_path: Path
) -> None:
    video_file = _write_tiny_mp4(tmp_path / "sample.mp4")

    with TestClient(app) as client:
        for gps_field in (None, ("", b"", "application/octet-stream")):
            with video_file.open("rb") as vf:
                files = {"video": ("sample.mp4", vf, "video/mp4")}
                if gps_field is not None:
                    files["gps_file"] = gps_field
                upload_resp = client.post(
                    "/api/v1/audits/upload",
                    data={
                        "title": "E2E Corridor",
                        "assumed_speed_kmh": "70",
                        "is_wet_or_low_vis": "true",
                    },
                    files=files,
                )

            assert upload_resp.status_code == 202, upload_resp.text
            upload_model = schemas.UploadResponse(**upload_resp.json())
            job_id = upload_model.job_id

            status_resp = client.get(f"/api/v1/audits/{job_id}/status")
            assert status_resp.status_code == 200
            status_model = schemas.JobStatusResponse(**status_resp.json())
            assert status_model.status == "completed"
            assert status_model.progress == 100

            tel_resp = client.get(f"/api/v1/audits/{job_id}/telemetry")
            assert tel_resp.status_code == 200
            tel_model = schemas.TelemetryResponse(**tel_resp.json())
            assert tel_model.gps_source == "interpolated"

            int_resp = client.get(f"/api/v1/audits/{job_id}/interventions")
            assert int_resp.status_code == 200
            int_model = schemas.InterventionsResponse(**int_resp.json())
            assert int_model.job_id == job_id

            exp_resp = client.get(f"/api/v1/audits/{job_id}/export")
            assert exp_resp.status_code == 200
            assert f'filename="{job_id}_audit_report.json"' in exp_resp.headers.get(
                "content-disposition", ""
            )
            exp_model = schemas.ExportAuditResponse(**exp_resp.json())
            assert exp_model.job_id == job_id


def test_worst_case_http_errors(isolated_storage: dict[str, Path], tmp_path: Path) -> None:
    video_file = _write_tiny_mp4(tmp_path / "valid.mp4")

    with TestClient(app) as client:
        # 400 on .txt video upload
        bad_vid = client.post(
            "/api/v1/audits/upload",
            data={"title": "Bad Video"},
            files={"video": ("notes.txt", b"not a video", "text/plain")},
        )
        assert bad_vid.status_code == 400

        # 400 on invalid .json gps_file
        with video_file.open("rb") as vf:
            bad_gps = client.post(
                "/api/v1/audits/upload",
                data={"title": "Bad GPS"},
                files={
                    "video": ("valid.mp4", vf, "video/mp4"),
                    "gps_file": ("track.json", b"{}", "application/json"),
                },
            )
        assert bad_gps.status_code == 400

        # 404 on unknown job_id
        assert client.get("/api/v1/audits/missing_id/status").status_code == 404
        assert client.get("/api/v1/audits/missing_id/telemetry").status_code == 404
        assert client.get("/api/v1/audits/missing_id/interventions").status_code == 404
        assert client.get("/api/v1/audits/missing_id/export").status_code == 404

        # 409 while processing
        database.create_audit(job_id="job_proc", title="Still Running")
        database.update_audit_status("job_proc", "processing", 40, "Running CV")
        assert client.get("/api/v1/audits/job_proc/telemetry").status_code == 409

        # 400 when failed
        database.create_audit(job_id="job_fail", title="Broken Job")
        database.update_audit_status(
            "job_fail", "failed", 0, "Pipeline Failed", error="Corrupt video"
        )
        fail_resp = client.get("/api/v1/audits/job_fail/telemetry")
        assert fail_resp.status_code == 400
        assert "Corrupt video" in fail_resp.json()["detail"]
