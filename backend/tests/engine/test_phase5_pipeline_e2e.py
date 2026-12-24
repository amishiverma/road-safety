"""Phase 5 end-to-end integration tests for analyzer, benchmarks, and CLI."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import cv2
import numpy as np

from app.engine import (
    RawDetection,
    analyze_video,
    compute_benchmarks,
    extract_blackspot_snapshots,
    resolve_ffprobe_bin,
)
from app.engine.cli import main as cli_main
from tests.engine.test_phase2_visibility import (
    _make_day_frame,
    _make_night_glare_frame,
    _make_rain_haze_frame,
)


def _write_clip(path: Path, frames: list[np.ndarray], fps: float = 10.0) -> Path:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (640, 360),
    )
    assert writer.isOpened()
    for frame in frames:
        writer.write(frame)
    writer.release()
    return path


class ScenarioMockDetector:
    """Mock detector injecting VRU/sign hazards cleanly into e2e integration tests."""

    def __init__(self, detections: list[RawDetection]) -> None:
        self._detections = detections

    def detect(self, frame_bgr: np.ndarray) -> list[RawDetection]:
        return list(self._detections)


def test_e2e_day_rural_curve_with_real_gps(tmp_path: Path, outputs_dir: Path) -> None:
    clip = _write_clip(tmp_path / "day_curve.mp4", [_make_day_frame() for _ in range(30)], fps=10.0)
    geo = [
        {
            "t_sec": 0,
            "lat": 20.2961,
            "lon": 85.8245,
            "actual_speed_kmh": 42.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 400.0,
        },
        {
            "t_sec": 1,
            "lat": 20.2963,
            "lon": 85.8247,
            "actual_speed_kmh": 72.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 115.0,
            "is_junction": True,
            "is_curve": True,
        },
        {
            "t_sec": 2,
            "lat": 20.2965,
            "lon": 85.8249,
            "actual_speed_kmh": 45.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 380.0,
        },
    ]

    progress_events: list[tuple[int, str]] = []
    result = analyze_video(
        clip,
        geo,
        output_dir=outputs_dir,
        job_id="day_01",
        detector=ScenarioMockDetector([RawDetection("person", 0.90, (25, 180, 85, 320))]),
        progress_callback=lambda pct, step: progress_events.append((pct, step)),
    )

    assert result.gps_source == "real"
    assert result.synthetic_gps_fallback is False
    assert result.is_wet_or_low_vis is False
    assert result.video_url == "/static/outputs/day_01_annotated.mp4"
    assert Path(result.video_path).is_file()
    assert len(result.timeline) == 3

    # Verify second 1 flagged pedestrian_shoulder + no_sign_warning and CRITICAL risk + snapshot.
    sec1 = result.timeline[1]
    assert sec1.condition == "day"
    assert "pedestrian_shoulder" in sec1.detections
    assert "no_sign_warning" in sec1.detections
    assert sec1.risk_level == "CRITICAL"
    assert len(result.snapshots) >= 1
    assert result.snapshots[0].snapshot_url.startswith("/static/outputs/")
    assert Path(result.snapshots[0].snapshot_path).is_file()
    assert len(progress_events) >= 2

    # Verify browser-playable H.264 stream via ffprobe.
    probe = subprocess.run(
        [
            resolve_ffprobe_bin(),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,pix_fmt",
            "-of",
            "json",
            result.video_path,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    stream = json.loads(probe.stdout)["streams"][0]
    assert stream["codec_name"] == "h264"
    assert stream["pix_fmt"] == "yuv420p"


def test_e2e_night_glare_with_synthetic_gps_fallback(tmp_path: Path, outputs_dir: Path) -> None:
    clip = _write_clip(
        tmp_path / "night_glare.mp4",
        [_make_night_glare_frame() for _ in range(20)],
        fps=10.0,
    )
    wrapped_geo = {
        "synthetic_gps_fallback": True,
        "timeline": [
            {
                "t_sec": 0,
                "lat": 20.3010,
                "lon": 85.8300,
                "actual_speed_kmh": 68.0,
                "posted_speed_kmh": 60.0,
                "curve_radius_m": 120.0,
                "is_curve": True,
            },
            {
                "t_sec": 1,
                "lat": 20.3013,
                "lon": 85.8303,
                "actual_speed_kmh": 70.0,
                "posted_speed_kmh": 60.0,
                "curve_radius_m": 115.0,
                "is_curve": True,
            },
        ],
    }

    result = analyze_video(
        clip,
        wrapped_geo,
        output_dir=outputs_dir,
        job_id="night_01",
        detector=ScenarioMockDetector([]),
    )

    assert result.synthetic_gps_fallback is True
    assert result.gps_source == "interpolated"
    assert result.summary.fallback_triggered_pct == 100.0
    assert all(f.condition == "night_glare" for f in result.timeline)
    assert all(f.fallback_active is True for f in result.timeline)
    assert all(f.synthetic_gps_fallback is True for f in result.timeline)
    assert all(f.gps_source == "interpolated" for f in result.timeline)


def test_e2e_monsoon_rain_wet_flag_propagates(tmp_path: Path, outputs_dir: Path) -> None:
    clip = _write_clip(
        tmp_path / "monsoon.mp4",
        [_make_rain_haze_frame() for _ in range(20)],
        fps=10.0,
    )
    geo = [
        {
            "t_sec": 0,
            "lat": 18.7500,
            "lon": 73.4000,
            "actual_speed_kmh": 62.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 140.0,
            "is_curve": True,
        },
        {
            "t_sec": 1,
            "lat": 18.7502,
            "lon": 73.4002,
            "actual_speed_kmh": 66.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 130.0,
            "is_curve": True,
        },
    ]

    result = analyze_video(
        clip,
        geo,
        output_dir=outputs_dir,
        job_id="rain_01",
        is_wet_or_low_vis=True,
        detector=ScenarioMockDetector([]),
    )

    assert result.is_wet_or_low_vis is True
    assert all(f.is_wet_or_low_vis is True for f in result.timeline)
    assert all(f.condition == "rain_low_vis" for f in result.timeline)
    assert all(f.fallback_active is True for f in result.timeline)

    # Verify post-clustering blackspot snapshot helper for Vrinda's pipeline.py.
    clustered_snaps = extract_blackspot_snapshots(
        clip,
        [{"blackspot_id": "bs_01", "start_sec": 0, "end_sec": 1, "lat": 18.7501, "lon": 73.4001}],
        result.timeline,
        output_dir=outputs_dir,
        job_id="rain_01",
    )
    assert len(clustered_snaps) == 1
    assert clustered_snaps[0].snapshot_url == "/static/outputs/rain_01_bs_01_t0000.jpg"
    assert Path(clustered_snaps[0].snapshot_path).is_file()


def test_benchmarks_cover_all_conditions_and_fallback() -> None:
    payload = compute_benchmarks(samples_per_condition=2)
    assert payload["fallback_confidence_threshold"] == 0.45
    by_cond = {row["condition"]: row for row in payload["conditions"]}
    assert set(by_cond.keys()) == {"day", "night_clear", "night_glare", "rain_low_vis"}
    assert by_cond["day"]["fallback_rate_pct"] == 0.0
    assert by_cond["night_glare"]["fallback_rate_pct"] == 100.0
    assert by_cond["rain_low_vis"]["fallback_rate_pct"] == 100.0


def test_cli_end_to_end_json_output(tmp_path: Path, outputs_dir: Path) -> None:
    clip = _write_clip(tmp_path / "cli_clip.mp4", [_make_day_frame() for _ in range(10)], fps=10.0)
    geo_file = tmp_path / "geo.json"
    geo_file.write_text(
        json.dumps(
            [
                {
                    "t_sec": 0,
                    "lat": 20.2961,
                    "lon": 85.8245,
                    "actual_speed_kmh": 65.0,
                    "posted_speed_kmh": 60.0,
                    "curve_radius_m": 120.0,
                }
            ]
        ),
        encoding="utf-8",
    )
    telemetry_out = tmp_path / "telemetry.json"
    rc = cli_main(
        [
            "--video",
            str(clip),
            "--geo",
            str(geo_file),
            "--output-dir",
            str(outputs_dir),
            "--job-id",
            "cli_01",
            "--wet",
            "--synthetic-gps",
            "--telemetry-out",
            str(telemetry_out),
        ]
    )
    assert rc == 0
    saved = json.loads(telemetry_out.read_text(encoding="utf-8"))
    assert saved["is_wet_or_low_vis"] is True
    assert saved["synthetic_gps_fallback"] is True
    assert saved["gps_source"] == "interpolated"
    assert saved["video_url"] == "/static/outputs/cli_01_annotated.mp4"
