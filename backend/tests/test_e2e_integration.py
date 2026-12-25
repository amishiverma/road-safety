"""Phase 5A end-to-end backend integration tests (Vrinda + Tanishq + Yash)."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import schemas  # noqa: E402
from app.main import app  # noqa: E402
from app.services import pipeline  # noqa: E402

REQUIRED_ENDPOINTS = [
    "/health",
    "/api/v1/presets",
    "/api/v1/geo/corridors",
    "/api/v1/audits/upload",
    "/api/v1/audits/{job_id}/status",
    "/api/v1/audits/{job_id}/telemetry",
    "/api/v1/audits/{job_id}/map",
    "/api/v1/audits/{job_id}/interventions",
    "/api/v1/benchmarks",
    "/api/v1/audits/{job_id}/export",
]


def _write_tiny_mp4(dest: Path, fps: float = 10.0, num_frames: int = 30) -> Path:
    width, height = 320, 240
    writer = cv2.VideoWriter(
        str(dest),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (width, height),
    )
    assert writer.isOpened(), f"Failed to create test video at {dest}"
    try:
        for i in range(num_frames):
            frame = np.full((height, width, 3), (i * 6 + 40) % 255, dtype=np.uint8)
            cv2.rectangle(frame, (0, height // 2), (width, height), (55, 58, 60), -1)
            cv2.line(frame, (90, height), (145, height // 2 + 8), (225, 225, 225), 3)
            cv2.line(frame, (230, height), (175, height // 2 + 8), (225, 225, 225), 3)
            writer.write(frame)
    finally:
        writer.release()
    return dest


@pytest.fixture()
def live_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """Isolated temp DB and storage WITHOUT VEGA_PIPELINE_STUB_ONLY so live engine runs."""
    storage_dir = tmp_path / "storage"
    (storage_dir / "uploads").mkdir(parents=True, exist_ok=True)
    (storage_dir / "outputs").mkdir(parents=True, exist_ok=True)
    (storage_dir / "presets").mkdir(parents=True, exist_ok=True)
    db_file = tmp_path / "e2e_vega.db"

    monkeypatch.setenv("VEGA_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("VEGA_DB_PATH", str(db_file))
    monkeypatch.delenv("VEGA_PIPELINE_STUB_ONLY", raising=False)
    return {"storage": storage_dir, "presets": storage_dir / "presets", "db": db_file}


def test_openapi_registers_health_and_all_9_endpoints() -> None:
    with TestClient(app) as client:
        openapi = client.get("/openapi.json").json()
        paths = set(openapi["paths"].keys())

        assert not any("/api/v1/api/v1" in p for p in paths), f"Double prefix found in {paths}"

        geo_mounted = "/api/v1/geo/corridors" in paths
        for endpoint in REQUIRED_ENDPOINTS:
            if endpoint in ("/api/v1/geo/corridors", "/api/v1/audits/{job_id}/map") and not geo_mounted:
                pytest.skip("routes/geo.py not mounted (missing geo dependencies)")
            assert endpoint in paths, f"Missing endpoint {endpoint} in OpenAPI paths: {sorted(paths)}"


def test_geo_corridors_and_presets_contract() -> None:
    with TestClient(app) as client:
        presets_resp = client.get("/api/v1/presets")
        assert presets_resp.status_code == 200
        presets = [schemas.PresetCard(**p) for p in presets_resp.json()]

        for preset in presets:
            for suffix, model_cls in (
                ("telemetry", schemas.TelemetryResponse),
                ("map", schemas.MapResponse),
                ("interventions", schemas.InterventionsResponse),
                ("export", schemas.ExportAuditResponse),
            ):
                resp = client.get(f"/api/v1/audits/{preset.job_id}/{suffix}")
                assert resp.status_code == 200, f"{suffix} failed for {preset.job_id}: {resp.text}"
                model_cls(**resp.json())

        openapi_paths = client.get("/openapi.json").json()["paths"]
        if "/api/v1/geo/corridors" not in openapi_paths:
            pytest.skip("routes/geo.py not mounted")

        corridors_resp = client.get("/api/v1/geo/corridors")
        assert corridors_resp.status_code == 200
        payload = corridors_resp.json()
        assert isinstance(payload, list) and len(payload) >= 1
        for item in payload:
            schemas.CorridorItem(**item)


def test_live_upload_e2e_with_real_engine(
    live_env: dict[str, Path], tmp_path: Path
) -> None:
    video_file = _write_tiny_mp4(tmp_path / "live_sample.mp4")

    with TestClient(app) as client:
        with video_file.open("rb") as vf:
            upload_resp = client.post(
                "/api/v1/audits/upload",
                data={"title": "Phase 5A Live Corridor", "assumed_speed_kmh": "68"},
                files={"video": ("live_sample.mp4", vf, "video/mp4")},
            )
        assert upload_resp.status_code == 202, upload_resp.text
        job_id = schemas.UploadResponse(**upload_resp.json()).job_id

        status_resp = client.get(f"/api/v1/audits/{job_id}/status")
        assert status_resp.status_code == 200
        status_model = schemas.JobStatusResponse(**status_resp.json())
        assert status_model.status == "completed", status_model
        assert status_model.progress == 100

        tel_resp = client.get(f"/api/v1/audits/{job_id}/telemetry")
        assert tel_resp.status_code == 200, tel_resp.text
        tel_model = schemas.TelemetryResponse(**tel_resp.json())
        assert tel_model.job_id == job_id
        assert tel_model.gps_source == "interpolated"
        assert len(tel_model.timeline) >= 2
        assert all(pt.curve_radius_m > 0 for pt in tel_model.timeline)

        int_resp = client.get(f"/api/v1/audits/{job_id}/interventions")
        assert int_resp.status_code == 200
        int_model = schemas.InterventionsResponse(**int_resp.json())
        assert int_model.job_id == job_id

        exp_resp = client.get(f"/api/v1/audits/{job_id}/export")
        assert exp_resp.status_code == 200
        exp_model = schemas.ExportAuditResponse(**exp_resp.json())
        assert exp_model.job_id == job_id

        bench_resp = client.get("/api/v1/benchmarks")
        assert bench_resp.status_code == 200
        bench_model = schemas.BenchmarksResponse(**bench_resp.json())
        assert len(bench_model.conditions) >= 3
        assert all("0.45" in c.fallback_activation_condition for c in bench_model.conditions)
        assert all(
            c.sign_recall_pct is not None and c.sign_recall_pct > 1.0
            for c in bench_model.conditions
        )
        assert all(c.fallback_rate_pct is not None for c in bench_model.conditions)

        # Also confirm annotated video file exists on disk in temp storage
        annotated = live_env["storage"] / "outputs" / f"{job_id}_annotated.mp4"
        assert annotated.is_file() and annotated.stat().st_size > 0

        map_resp = client.get(f"/api/v1/audits/{job_id}/map")
        assert map_resp.status_code == 200, map_resp.text
        map_model = schemas.MapResponse(**map_resp.json())
        assert map_model.job_id == job_id
        assert len(map_model.center) == 2
        assert len(map_model.segments) >= 1


def test_tanishq_adapter_normalizers() -> None:
    """Verify pipeline adapters normalize Tanishq's exact field names cleanly."""
    geo_norm = pipeline._normalize_geo_point(
        {
            "time_sec": 4,
            "lat": 19.076,
            "lon": 72.8777,
            "actual_speed_kmh": 74.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 120.0,
            "is_wet_or_low_vis": False,
            "synthetic_gps_fallback": True,
        },
        idx=4,
        default_synthetic_gps_fallback=True,
    )
    assert schemas.GeoTimelinePoint(**geo_norm).t_sec == 4

    bs_norm = pipeline._normalize_blackspot(
        {
            "id": "bs_1_3",
            "lat": 19.0761,
            "lon": 72.8778,
            "start_sec": 1,
            "end_sec": 3,
            "peak_excess_kmh": 18.5,
            "primary_cause": "pedestrian",
            "severity": "high",
        },
        idx=1,
    )
    bs_model = schemas.BlackspotItem(**bs_norm)
    assert bs_model.blackspot_id == "bs_1_3"
    assert bs_model.peak_speed_excess_kmh == 18.5
    assert bs_model.severity == "HIGH"
    assert bs_model.snapshot_url is None


def test_corridor_id_and_wet_flag_flow_end_to_end(
    live_env: dict[str, Path], tmp_path: Path
) -> None:
    """Verify corridor_id coordinates and is_wet_or_low_vis propagate to telemetry."""
    video_file = _write_tiny_mp4(tmp_path / "wet_corridor.mp4")

    with TestClient(app) as client:
        corridors = client.get("/api/v1/geo/corridors").json()
        nh16 = next(c for c in corridors if c["corridor_id"] == "nh16_odisha")
        assert 20.0 <= nh16["start_lat"] <= 21.0
        assert 85.0 <= nh16["start_lon"] <= 86.5

        with video_file.open("rb") as vf:
            upload_resp = client.post(
                "/api/v1/audits/upload",
                data={
                    "title": "NH-48 Wet Corridor",
                    "corridor_id": "nh48_mumbai_pune",
                    "assumed_speed_kmh": "68",
                    "is_wet_or_low_vis": "true",
                },
                files={"video": ("wet_corridor.mp4", vf, "video/mp4")},
            )
        assert upload_resp.status_code == 202
        job_id = upload_resp.json()["job_id"]

        tel = client.get(f"/api/v1/audits/{job_id}/telemetry").json()
        tel_model = schemas.TelemetryResponse(**tel)
        assert tel_model.is_wet_or_low_vis is True
        assert tel_model.synthetic_gps_fallback is True
        assert all(pt.is_wet_or_low_vis is True for pt in tel_model.timeline)
        assert 18.7 <= tel_model.timeline[0].lat <= 18.8
        assert 73.3 <= tel_model.timeline[0].lon <= 73.5
