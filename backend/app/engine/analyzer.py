"""End-to-end Video Analyzer orchestrating CV, physics, HUD render, and snapshots.

Pure Python + OpenCV + YOLOv8n + FFmpeg (zero FastAPI/SQLite dependencies).
Entry point for Vrinda's services/pipeline.py and standalone CLI.
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

import cv2
import numpy as np

from app.engine.annotator import (
    draw_hud_overlay,
    save_blackspot_snapshot,
    transcode_to_h264,
)
from app.engine.contracts import (
    DEFAULT_STATIC_OUTPUT_PREFIX,
    AuditEngineResult,
    GeoTimelinePoint,
    GpsSource,
    SnapshotRecord,
    TelemetryFrame,
    format_output_url,
    normalize_geo_timeline,
)
from app.engine.cv_detector import (
    DEFAULT_SAMPLE_FPS,
    SIGN_LOOKBACK_SEC,
    DetectedBox,
    FrameCVAnalysis,
    ObjectDetector,
    RawDetection,
    YOLOv8Detector,
    aggregate_second_cv,
    analyze_frame_cv,
    compute_sampling_step,
)
from app.engine.safe_speed import evaluate_timeline_point, summarize_timeline


def _find_nearest_point_index(t_sec: int, points: Sequence[GeoTimelinePoint]) -> int:
    """Return index of the GeoTimelinePoint matching or closest before t_sec."""
    best_idx = 0
    for idx, pt in enumerate(points):
        if pt.t_sec <= t_sec:
            best_idx = idx
        else:
            break
    return best_idx


def _default_detector(allow_unavailable: bool = True) -> YOLOv8Detector:
    return YOLOv8Detector(allow_unavailable=allow_unavailable)


def analyze_video(
    video_path: str | Path,
    geo_timeline: Sequence[Mapping[str, Any] | GeoTimelinePoint] | Mapping[str, Any],
    *,
    output_dir: str | Path = "backend/storage/outputs",
    job_id: str = "audit_local",
    is_wet_or_low_vis: bool | None = None,
    synthetic_gps_fallback: bool | None = None,
    gps_source: GpsSource | None = None,
    detector: ObjectDetector | Callable[[np.ndarray], Sequence[RawDetection]] | None = None,
    target_sample_fps: float = DEFAULT_SAMPLE_FPS,
    render_video: bool = True,
    save_critical_snapshots: bool = True,
    static_prefix: str = DEFAULT_STATIC_OUTPUT_PREFIX,
    progress_callback: Callable[[int, str], None] | None = None,
) -> AuditEngineResult:
    """Run full CV + physics analysis and produce annotated H.264 MP4 + telemetry.

    Consumes standardized geo_timeline fields (curve_radius_m, posted_speed_kmh,
    is_wet_or_low_vis, synthetic_gps_fallback, gps_source) and propagates
    locked fields cleanly into output telemetry and SnapshotRecords.
    """
    src_path = Path(video_path)
    if not src_path.is_file():
        raise FileNotFoundError(f"Input video not found: {src_path}")

    norm = normalize_geo_timeline(
        geo_timeline,
        is_wet_or_low_vis=is_wet_or_low_vis,
        synthetic_gps_fallback=synthetic_gps_fallback,
        gps_source=gps_source,
    )

    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    active_detector = detector if detector is not None else _default_detector(allow_unavailable=True)

    cap = cv2.VideoCapture(str(src_path))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV failed to open video: {src_path}")

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if fps <= 0.0 or not np.isfinite(fps):
            fps = 10.0
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        if width <= 0 or height <= 0:
            raise RuntimeError(f"Invalid video dimensions ({width}x{height}) in {src_path}")

        step = compute_sampling_step(fps, target_sample_fps=target_sample_fps)

        if progress_callback:
            progress_callback(40, "Running CV Visibility & Safe Speed Engine")

        # Pass 1: sample at 2-3 FPS across the video and bucket by GeoTimelinePoint index.
        per_point_analyses: dict[int, list[FrameCVAnalysis]] = {}
        per_point_sample_frame: dict[int, np.ndarray] = {}
        last_analysis: FrameCVAnalysis | None = None
        last_frame: np.ndarray | None = None

        frame_idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            t_sec = int(frame_idx // fps)
            pt_idx = _find_nearest_point_index(t_sec, norm.points)
            pt = norm.points[pt_idx]

            is_sampled = (frame_idx % step == 0) or (pt_idx not in per_point_analyses)
            if is_sampled:
                analysis = analyze_frame_cv(
                    frame,
                    detector=active_detector,
                    is_wet_or_low_vis=norm.is_wet_or_low_vis,
                    is_junction=pt.is_junction,
                    is_curve=pt.is_curve,
                    curve_radius_m=pt.curve_radius_m,
                    sign_detected_recently=False,
                )
                per_point_analyses.setdefault(pt_idx, []).append(analysis)
                if pt_idx not in per_point_sample_frame or len(analysis.boxes) > 0:
                    per_point_sample_frame[pt_idx] = frame.copy()
                last_analysis = analysis
                last_frame = frame.copy()

            frame_idx += 1

        if frame_idx == 0 or last_analysis is None:
            raise RuntimeError(f"Video contains zero readable frames: {src_path}")
    finally:
        cap.release()

    # Build per-second TelemetryFrames with rolling sign lookback.
    timeline: list[TelemetryFrame] = []
    boxes_by_point: dict[int, tuple[DetectedBox, ...]] = {}
    sign_history: deque[bool] = deque(maxlen=SIGN_LOOKBACK_SEC)
    snapshots: list[SnapshotRecord] = []

    fallback_analysis = last_analysis
    for idx, pt in enumerate(norm.points):
        bucket = per_point_analyses.get(idx)
        if bucket:
            agg = aggregate_second_cv(bucket, pt, recent_sign_history=sign_history)
            fallback_analysis = agg
        else:
            agg = aggregate_second_cv([fallback_analysis], pt, recent_sign_history=sign_history)

        sign_history.append(agg.sign_detected)
        boxes_by_point[idx] = agg.boxes

        telemetry_pt = evaluate_timeline_point(
            pt,
            visibility_score=agg.visibility_score,
            condition=agg.condition,
            cv_confidence=agg.cv_confidence,
            detections=agg.detections,
            is_wet_or_low_vis=norm.is_wet_or_low_vis,
            synthetic_gps_fallback=norm.synthetic_gps_fallback,
            gps_source=norm.gps_source,
        )
        timeline.append(telemetry_pt)

        if save_critical_snapshots and telemetry_pt.risk_level == "CRITICAL":
            snap_frame = per_point_sample_frame.get(idx, last_frame)
            if snap_frame is not None:
                snapshots.append(
                    save_blackspot_snapshot(
                        snap_frame,
                        output_dir=out_dir,
                        job_id=job_id,
                        blackspot_id=f"frame_{telemetry_pt.t_sec:04d}",
                        t_sec=telemetry_pt.t_sec,
                        lat=telemetry_pt.lat,
                        lon=telemetry_pt.lon,
                        telemetry=telemetry_pt,
                        boxes=agg.boxes,
                        static_prefix=static_prefix,
                    )
                )

    summary = summarize_timeline(timeline, distance_km=norm.distance_km)

    safe_job = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in job_id)
    final_mp4_name = f"{safe_job}_annotated.mp4"
    final_mp4_path = out_dir / final_mp4_name

    if render_video:
        if progress_callback:
            progress_callback(75, "Rendering HUD Annotated Video")

        raw_mp4_path = out_dir / f".{safe_job}_raw_tmp.mp4"
        cap_render = cv2.VideoCapture(str(src_path))
        if not cap_render.isOpened():
            raise RuntimeError(f"OpenCV failed to reopen video for render: {src_path}")

        writer = cv2.VideoWriter(
            str(raw_mp4_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            fps,
            (width, height),
        )
        if not writer.isOpened():
            cap_render.release()
            raise RuntimeError(f"Failed to open VideoWriter for {raw_mp4_path}")

        try:
            r_idx = 0
            while True:
                ok, frame = cap_render.read()
                if not ok:
                    break
                t_sec = int(r_idx // fps)
                pt_idx = _find_nearest_point_index(t_sec, norm.points)
                annotated = draw_hud_overlay(
                    frame,
                    timeline[pt_idx],
                    boxes=boxes_by_point.get(pt_idx, ()),
                )
                writer.write(annotated)
                r_idx += 1
        finally:
            writer.release()
            cap_render.release()

        if progress_callback:
            progress_callback(85, "Transcoding Annotated Video to H.264")
        transcode_to_h264(raw_mp4_path, final_mp4_path, remove_raw=True)

    return AuditEngineResult(
        job_id=job_id,
        video_path=str(final_mp4_path) if render_video else str(src_path),
        video_url=format_output_url(final_mp4_name, static_prefix=static_prefix)
        if render_video
        else "",
        gps_source=norm.gps_source,
        synthetic_gps_fallback=norm.synthetic_gps_fallback,
        is_wet_or_low_vis=norm.is_wet_or_low_vis,
        summary=summary,
        timeline=timeline,
        snapshots=snapshots,
    )


def extract_blackspot_snapshots(
    video_path: str | Path,
    blackspots: Sequence[Mapping[str, Any]],
    timeline: Sequence[TelemetryFrame],
    *,
    output_dir: str | Path = "backend/storage/outputs",
    job_id: str = "audit_local",
    static_prefix: str = DEFAULT_STATIC_OUTPUT_PREFIX,
) -> list[SnapshotRecord]:
    """Extract peak-risk JPEG snapshots into storage/outputs/ for clustered blackspots.

    Designed for Vrinda's services/pipeline.py after Tanishq's aggregator.py runs.
    """
    src_path = Path(video_path)
    if not src_path.is_file():
        raise FileNotFoundError(f"Video not found for blackspot snapshots: {src_path}")

    if not blackspots:
        return []

    cap = cv2.VideoCapture(str(src_path))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV failed to open video: {src_path}")

    telemetry_by_sec = {frame.t_sec: frame for frame in timeline}
    records: list[SnapshotRecord] = []

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 10.0)
        if fps <= 0.0:
            fps = 10.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        for idx, bs in enumerate(blackspots, start=1):
            bs_id = str(bs.get("blackspot_id") or f"bs_{idx:02d}")
            start_sec = int(bs.get("start_sec", 0))
            end_sec = int(bs.get("end_sec", start_sec))
            mid_sec = (start_sec + end_sec) // 2

            target_frame = max(0, int(round(mid_sec * fps)))
            if total_frames > 0:
                target_frame = min(total_frames - 1, target_frame)

            cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
            ok, frame = cap.read()
            if not ok:
                continue

            lat = float(bs.get("lat", 0.0))
            lon = float(bs.get("lon", 0.0))
            tel = telemetry_by_sec.get(mid_sec) or telemetry_by_sec.get(start_sec)
            records.append(
                save_blackspot_snapshot(
                    frame,
                    output_dir=output_dir,
                    job_id=job_id,
                    blackspot_id=bs_id,
                    t_sec=mid_sec,
                    lat=lat,
                    lon=lon,
                    telemetry=tel,
                    static_prefix=static_prefix,
                )
            )
    finally:
        cap.release()

    return records
