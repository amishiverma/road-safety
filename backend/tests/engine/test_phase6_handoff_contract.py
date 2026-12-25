"""Phase 6 handoff contract tests verifying Vrinda + Tanishq integration shapes."""

from __future__ import annotations

import json
from pathlib import Path

from app.engine import analyze_video, compute_benchmarks
from app.engine.cli import main as cli_main
from tests.engine.test_phase2_visibility import _make_day_frame
from tests.engine.test_phase5_pipeline_e2e import ScenarioMockDetector, _write_clip


def test_handoff_telemetry_json_matches_vrinda_and_tanishq_contracts(
    tmp_path: Path,
    outputs_dir: Path,
) -> None:
    clip = _write_clip(tmp_path / "handoff.mp4", [_make_day_frame() for _ in range(20)], fps=10.0)
    geo_timeline = {
        "gps_source": "interpolated",
        "synthetic_gps_fallback": True,
        "is_wet_or_low_vis": True,
        "timeline": [
            {
                "t_sec": 0,
                "lat": 20.2961,
                "lon": 85.8245,
                "actual_speed_kmh": 72.0,
                "posted_speed_kmh": 60.0,
                "curve_radius_m": 115.0,
                "is_junction": True,
                "is_curve": True,
            },
            {
                "t_sec": 1,
                "lat": 20.2963,
                "lon": 85.8247,
                "actual_speed_kmh": 45.0,
                "posted_speed_kmh": 60.0,
                "curve_radius_m": 450.0,
                "is_junction": False,
                "is_curve": False,
            },
        ],
    }

    payload = analyze_video(
        clip,
        geo_timeline,
        output_dir=outputs_dir,
        job_id="audit_9f2a1c",
        detector=ScenarioMockDetector([]),
    ).to_dict()

    # Top-level locked contract keys
    assert payload["job_id"] == "audit_9f2a1c"
    assert payload["video_url"] == "/static/outputs/audit_9f2a1c_annotated.mp4"
    assert payload["gps_source"] == "interpolated"
    assert payload["synthetic_gps_fallback"] is True
    assert payload["is_wet_or_low_vis"] is True

    # Summary keys from 11-page Endpoint #5
    expected_summary_keys = {
        "distance_km",
        "duration_sec",
        "avg_actual_speed_kmh",
        "avg_safe_speed_kmh",
        "critical_seconds",
        "safety_score",
        "fallback_triggered_pct",
    }
    assert expected_summary_keys.issubset(payload["summary"].keys())

    # Timeline item keys consumed by Amishi's View 2 & Tanishq's aggregator.py
    expected_timeline_keys = {
        "t_sec",
        "lat",
        "lon",
        "actual_speed_kmh",
        "posted_speed_kmh",
        "safe_speed_kmh",
        "curve_radius_m",
        "visibility_score",
        "condition",
        "cv_confidence",
        "fallback_active",
        "is_wet_or_low_vis",
        "synthetic_gps_fallback",
        "gps_source",
        "detections",
        "risk_level",
    }
    for item in payload["timeline"]:
        assert expected_timeline_keys.issubset(item.keys())

    # Snapshot URL strictly under /static/outputs/
    assert payload["snapshots"]
    assert payload["snapshots"][0]["snapshot_url"].startswith("/static/outputs/")


def test_cli_benchmarks_stdout_is_valid_json(capsys: object) -> None:
    rc = cli_main(["--benchmarks"])
    assert rc == 0
    captured = capsys.readouterr()  # type: ignore[attr-defined]
    frontend_rows = json.loads(captured.out)
    assert isinstance(frontend_rows, list)
    assert [row["condition"] for row in frontend_rows] == [
        "day_rural",
        "night_glare",
        "rain_low_vis",
    ]

    rc_det = cli_main(["--benchmarks-detailed"])
    assert rc_det == 0
    captured_det = capsys.readouterr()  # type: ignore[attr-defined]
    data = json.loads(captured_det.out)
    assert len(data["conditions"]) == 4
    assert compute_benchmarks()["fallback_confidence_threshold"] == 0.45
