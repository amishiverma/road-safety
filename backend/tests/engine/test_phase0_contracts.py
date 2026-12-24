"""Phase 0 unit and integration tests: isolation, contracts, and video fixture smoke."""

from __future__ import annotations

import ast
from pathlib import Path

import cv2
import pytest

from app.engine import (
    AuditEngineResult,
    GeoTimelinePoint,
    SnapshotRecord,
    TelemetryFrame,
    TelemetrySummary,
    compute_polyline_distance_km,
    format_output_url,
    normalize_geo_timeline,
)
from tests.engine.conftest import make_synthetic_frame

ENGINE_DIR = Path(__file__).resolve().parents[2] / "app" / "engine"
FORBIDDEN_PREFIXES = ("fastapi", "starlette", "sqlalchemy", "sqlite3", "app.routes", "app.services", "app.database")


def test_engine_has_zero_web_or_db_imports() -> None:
    """Ensure every module inside backend/app/engine/ stays pure Python."""
    py_files = list(ENGINE_DIR.glob("*.py"))
    assert py_files, "Expected at least one module in backend/app/engine"

    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(FORBIDDEN_PREFIXES), (
                        f"Forbidden import {alias.name!r} in {path.name}"
                    )
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(FORBIDDEN_PREFIXES), (
                    f"Forbidden import {node.module!r} in {path.name}"
                )


def test_normalize_flat_geo_timeline_defaults_and_distance(sample_geo_points: list[dict]) -> None:
    norm = normalize_geo_timeline(sample_geo_points)
    assert len(norm.points) == 4
    assert norm.synthetic_gps_fallback is False
    assert norm.gps_source == "real"
    assert norm.is_wet_or_low_vis is False
    assert norm.distance_km > 0.0
    assert norm.points[1].is_curve is True
    assert norm.points[3].curve_radius_m is None


def test_normalize_wrapped_geo_timeline_and_locked_flags(sample_geo_points: list[dict]) -> None:
    wrapped = {
        "synthetic_gps_fallback": True,
        "is_wet_or_low_vis": True,
        "timeline": list(reversed(sample_geo_points)),
    }
    norm = normalize_geo_timeline(wrapped)
    # Sorted by t_sec ascending
    assert [pt.t_sec for pt in norm.points] == [0, 1, 2, 3]
    # synthetic_gps_fallback=True implies gps_source="interpolated" when omitted
    assert norm.synthetic_gps_fallback is True
    assert norm.gps_source == "interpolated"
    assert norm.is_wet_or_low_vis is True
    assert all(pt.synthetic_gps_fallback is True for pt in norm.points)
    assert all(pt.gps_source == "interpolated" for pt in norm.points)
    assert all(pt.is_wet_or_low_vis is True for pt in norm.points)


def test_explicit_kwargs_override_wrapper_flags(sample_geo_points: list[dict]) -> None:
    wrapped = {
        "synthetic_gps_fallback": True,
        "gps_source": "interpolated",
        "is_wet_or_low_vis": False,
        "timeline": sample_geo_points,
    }
    norm = normalize_geo_timeline(
        wrapped,
        is_wet_or_low_vis=True,
        synthetic_gps_fallback=False,
        gps_source="real",
    )
    assert norm.is_wet_or_low_vis is True
    assert norm.synthetic_gps_fallback is False
    assert norm.gps_source == "real"


@pytest.mark.parametrize(
    "bad_payload",
    [
        [],
        {"timeline": []},
        {"points": []},
        {"wrong_key": []},
        [{"t_sec": -1, "lat": 20.0, "lon": 85.0, "actual_speed_kmh": 40.0}],
        [{"t_sec": 0, "lat": 95.0, "lon": 85.0, "actual_speed_kmh": 40.0}],
        [{"t_sec": 0, "lat": 20.0, "lon": 85.0, "actual_speed_kmh": 40.0, "gps_source": "fake"}],
        [{"t_sec": 0, "lat": float("nan"), "lon": 85.0, "actual_speed_kmh": 40.0}],
    ],
)
def test_normalize_geo_timeline_rejects_invalid_inputs(bad_payload: object) -> None:
    with pytest.raises(ValueError):
        normalize_geo_timeline(bad_payload)  # type: ignore[arg-type]


def test_degenerate_curve_radius_normalizes_to_none() -> None:
    pt = GeoTimelinePoint.from_mapping(
        {
            "t_sec": 0,
            "lat": 20.2961,
            "lon": 85.8245,
            "actual_speed_kmh": 50.0,
            "curve_radius_m": 0.0,
        }
    )
    assert pt.curve_radius_m is None
    assert pt.is_curve is False


def test_format_output_url_uses_storage_outputs_prefix() -> None:
    assert format_output_url("audit_1_bs_01.jpg") == "/static/outputs/audit_1_bs_01.jpg"
    assert format_output_url("/audit_1_annotated.mp4") == "/static/outputs/audit_1_annotated.mp4"


def test_audit_engine_result_serializes_all_locked_fields(outputs_dir: Path) -> None:
    snap_path = outputs_dir / "job_1_frame_0012.jpg"
    snap_url = format_output_url(snap_path.name)
    result = AuditEngineResult(
        job_id="job_1",
        video_path="sample.mp4",
        video_url=format_output_url("job_1_annotated.mp4"),
        gps_source="interpolated",
        synthetic_gps_fallback=True,
        is_wet_or_low_vis=True,
        summary=TelemetrySummary(
            distance_km=1.5,
            duration_sec=12,
            avg_actual_speed_kmh=64.0,
            avg_safe_speed_kmh=42.0,
            critical_seconds=4,
            safety_score=55,
            fallback_triggered_pct=25.0,
        ),
        timeline=[
            TelemetryFrame(
                t_sec=12,
                lat=20.2961,
                lon=85.8245,
                actual_speed_kmh=72.0,
                posted_speed_kmh=60.0,
                safe_speed_kmh=41.5,
                curve_radius_m=115.0,
                visibility_score=38,
                condition="rain_low_vis",
                cv_confidence=0.41,
                fallback_active=True,
                is_wet_or_low_vis=True,
                synthetic_gps_fallback=True,
                gps_source="interpolated",
                detections=["pedestrian_shoulder", "no_sign_warning"],
                risk_level="CRITICAL",
            )
        ],
        snapshots=[
            SnapshotRecord(
                blackspot_id="bs_01",
                t_sec=12,
                lat=20.2961,
                lon=85.8245,
                snapshot_path=str(snap_path),
                snapshot_url=snap_url,
            )
        ],
    )
    payload = result.to_dict()
    assert payload["gps_source"] == "interpolated"
    assert payload["synthetic_gps_fallback"] is True
    assert payload["is_wet_or_low_vis"] is True
    assert payload["snapshots"][0]["snapshot_url"] == "/static/outputs/job_1_frame_0012.jpg"
    assert payload["timeline"][0]["fallback_active"] is True


def test_integration_synthetic_video_fixture_roundtrip(tmp_path: Path) -> None:
    """Integration smoke check: OpenCV VideoWriter/VideoCapture works in this env."""
    video_path = tmp_path / "smoke.mp4"
    writer = cv2.VideoWriter(
        str(video_path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        10.0,
        (640, 360),
    )
    assert writer.isOpened()
    for _ in range(10):
        writer.write(make_synthetic_frame())
    writer.release()

    cap = cv2.VideoCapture(str(video_path))
    assert cap.isOpened()
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    ok, frame = cap.read()
    cap.release()

    assert ok is True
    assert frame_count == 10
    assert frame.shape == (360, 640, 3)


def test_compute_polyline_distance_km_zero_for_single_point() -> None:
    pt = GeoTimelinePoint.from_mapping(
        {"t_sec": 0, "lat": 20.2961, "lon": 85.8245, "actual_speed_kmh": 40.0}
    )
    assert compute_polyline_distance_km([pt]) == 0.0
