"""Phase 4 unit & integration tests for HUD overlay, snapshots, and H.264 transcoding."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.engine import (
    DetectedBox,
    TelemetryFrame,
    draw_hud_overlay,
    resolve_ffprobe_bin,
    save_blackspot_snapshot,
    transcode_to_h264,
)
from tests.engine.conftest import make_synthetic_frame


def _make_sample_telemetry(*, fallback_active: bool = True, synthetic_gps: bool = True) -> TelemetryFrame:
    return TelemetryFrame(
        t_sec=12,
        lat=20.2961,
        lon=85.8245,
        actual_speed_kmh=72.0,
        posted_speed_kmh=60.0,
        safe_speed_kmh=41.5,
        curve_radius_m=115.0,
        visibility_score=38,
        condition="night_glare",
        cv_confidence=0.41,
        fallback_active=fallback_active,
        is_wet_or_low_vis=True,
        synthetic_gps_fallback=synthetic_gps,
        gps_source="interpolated" if synthetic_gps else "real",
        detections=["pedestrian_shoulder", "no_sign_warning"],
        risk_level="CRITICAL",
    )


def test_draw_hud_overlay_modifies_copy_without_mutating_input() -> None:
    raw = make_synthetic_frame(width=640, height=360)
    raw_backup = raw.copy()
    telemetry = _make_sample_telemetry()
    boxes = [
        DetectedBox("pedestrian_shoulder", "person", 0.88, (30, 170, 90, 320)),
        DetectedBox("traffic_sign", "stop sign", 0.91, (510, 90, 560, 145)),
    ]

    annotated = draw_hud_overlay(raw, telemetry, boxes=boxes)
    assert np.array_equal(raw, raw_backup), "Input frame must not be mutated in place"
    assert annotated.shape == raw.shape
    assert not np.array_equal(annotated, raw)


def test_draw_hud_overlay_rejects_empty_frame() -> None:
    with pytest.raises(ValueError):
        draw_hud_overlay(np.array([], dtype=np.uint8), _make_sample_telemetry())


def test_save_blackspot_snapshot_writes_valid_jpeg_and_url(outputs_dir: Path) -> None:
    frame = make_synthetic_frame(width=640, height=360)
    telemetry = _make_sample_telemetry()
    boxes = [DetectedBox("cattle", "cow", 0.81, (420, 210, 540, 315))]

    record = save_blackspot_snapshot(
        frame,
        output_dir=outputs_dir,
        job_id="audit_9f2a1c",
        blackspot_id="bs_01",
        t_sec=12,
        lat=20.2961,
        lon=85.8245,
        telemetry=telemetry,
        boxes=boxes,
    )

    saved_file = Path(record.snapshot_path)
    assert saved_file.is_file()
    assert saved_file.parent == outputs_dir
    assert record.snapshot_url == "/static/outputs/audit_9f2a1c_bs_01_t0012.jpg"

    decoded = cv2.imread(str(saved_file))
    assert decoded is not None
    assert decoded.shape == (360, 640, 3)


def test_integration_h264_transcode_preserves_frames_and_codec(outputs_dir: Path) -> None:
    """Integration test: OpenCV mp4v -> ffmpeg H.264 (yuv420p) verified via ffprobe."""
    raw_mp4 = outputs_dir / "raw_temp.mp4"
    final_mp4 = outputs_dir / "audit_9f2a1c_annotated.mp4"

    fps = 10.0
    total_frames = 15
    writer = cv2.VideoWriter(
        str(raw_mp4),
        cv2.VideoWriter_fourcc(*"mp4v"),
        fps,
        (640, 360),
    )
    assert writer.isOpened()
    telemetry = _make_sample_telemetry()
    for _ in range(total_frames):
        annotated = draw_hud_overlay(make_synthetic_frame(), telemetry)
        writer.write(annotated)
    writer.release()

    out = transcode_to_h264(raw_mp4, final_mp4, remove_raw=True)
    assert out.is_file()
    assert not raw_mp4.exists()

    ffprobe_exe = resolve_ffprobe_bin()
    probe = subprocess.run(
        [
            ffprobe_exe,
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-show_entries",
            "stream=codec_name,pix_fmt,nb_frames,width,height",
            "-of",
            "json",
            str(final_mp4),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(probe.stdout)
    stream = info["streams"][0]
    assert stream["codec_name"] == "h264"
    assert stream["pix_fmt"] == "yuv420p"
    assert int(stream["nb_frames"]) == total_frames
    assert int(stream["width"]) == 640
    assert int(stream["height"]) == 360
