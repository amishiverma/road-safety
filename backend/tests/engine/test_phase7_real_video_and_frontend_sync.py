"""Phase 7 tests: Amishi frontend contract parity & real 720p video e2e smoke."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import cv2
import pytest

from app.engine import (
    YOLOv8Detector,
    analyze_video,
    compute_benchmarks,
    compute_frontend_benchmarks,
    extract_blackspot_snapshots,
    resolve_ffprobe_bin,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
REAL_SAMPLE_MP4 = REPO_ROOT / "frontend" / "src" / "assets" / "vid" / "heropgvid.mp4"


def test_frontend_benchmarks_match_benchmarks_drawer_contract() -> None:
    rows = compute_frontend_benchmarks(samples_per_condition=2)
    assert isinstance(rows, list)
    assert [r["condition"] for r in rows] == ["day_rural", "night_glare", "rain_low_vis"]

    required_keys = {
        "condition",
        "sign_recall_pct",
        "vru_precision_pct",
        "avg_cv_confidence",
        "fallback_rate_pct",
        "failure_mode",
    }
    for row in rows:
        assert required_keys.issubset(row.keys())
        assert 0.0 <= row["sign_recall_pct"] <= 100.0
        assert 0.0 <= row["vru_precision_pct"] <= 100.0
        assert 0.0 <= row["avg_cv_confidence"] <= 1.0
        assert 0.0 <= row["fallback_rate_pct"] <= 100.0
        assert isinstance(row["failure_mode"], str) and len(row["failure_mode"]) > 0

    # Detailed dict rows also include frontend-compatible pct/failure_mode aliases.
    detailed = compute_benchmarks(samples_per_condition=2)
    for row in detailed["conditions"]:
        assert "sign_recall_pct" in row
        assert "vru_precision_pct" in row
        assert isinstance(row["failure_mode"], str) and len(row["failure_mode"]) > 0


def test_integration_real_720p_video_with_yolov8n(outputs_dir: Path) -> None:
    """Run full engine + real YOLOv8n + H.264 render on repo's real 15s 720p video."""
    if not REAL_SAMPLE_MP4.is_file():
        pytest.skip(f"Real sample clip not found at {REAL_SAMPLE_MP4}")

    geo_timeline = {
        "gps_source": "interpolated",
        "synthetic_gps_fallback": True,
        "is_wet_or_low_vis": False,
        "timeline": [
            {
                "t_sec": t,
                "lat": round(12.5266 + t * 0.0012, 6),
                "lon": round(78.2149 - t * 0.0011, 6),
                "actual_speed_kmh": 76.0 if 4 <= t <= 7 else 52.0,
                "posted_speed_kmh": 60.0,
                "curve_radius_m": 115.0 if 4 <= t <= 7 else 420.0,
                "is_junction": t == 5,
                "is_curve": 4 <= t <= 7,
            }
            for t in range(15)
        ],
    }

    detector = YOLOv8Detector(conf_threshold=0.25, allow_unavailable=True)
    result = analyze_video(
        REAL_SAMPLE_MP4,
        geo_timeline,
        output_dir=outputs_dir,
        job_id="real_hero_15s",
        detector=detector,
        render_video=True,
        save_critical_snapshots=True,
    )

    assert len(result.timeline) == 15
    assert result.gps_source == "interpolated"
    assert result.synthetic_gps_fallback is True
    assert result.is_wet_or_low_vis is False
    assert result.summary.duration_sec == 15
    assert result.summary.critical_seconds >= 1
    assert result.video_url == "/static/outputs/real_hero_15s_annotated.mp4"
    assert Path(result.video_path).is_file()
    assert len(result.snapshots) >= 1

    # Verify annotated MP4 stream properties match source 1280x720 H.264 360 frames.
    probe = subprocess.run(
        [
            resolve_ffprobe_bin(),
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,pix_fmt,width,height,nb_frames",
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
    assert int(stream["width"]) == 1280
    assert int(stream["height"]) == 720
    assert int(stream["nb_frames"]) == 360

    # Verify post-clustering snapshot extraction on real 720p footage.
    snaps = extract_blackspot_snapshots(
        REAL_SAMPLE_MP4,
        [{"blackspot_id": "bs_01", "start_sec": 4, "end_sec": 7, "lat": 12.5326, "lon": 78.2094}],
        result.timeline,
        output_dir=outputs_dir,
        job_id="real_hero_15s",
    )
    assert len(snaps) == 1
    assert snaps[0].snapshot_url == "/static/outputs/real_hero_15s_bs_01_t0005.jpg"
    img = cv2.imread(snaps[0].snapshot_path)
    assert img is not None
    assert img.shape == (720, 1280, 3)
