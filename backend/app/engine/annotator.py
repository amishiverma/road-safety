"""HUD Video Annotator, Snapshot Extractor, and H.264 MP4 Transcoder.

Pure OpenCV + FFmpeg module (zero FastAPI/SQLite dependencies).
Renders YOLO bounding boxes, Actual/Posted/V_safe speed bar, Visibility gauge,
FALLBACK ACTIVE / SYNTHETIC GPS / WET pills, and SAFE/CAUTION/CRITICAL banners.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Sequence

import cv2
import numpy as np

from app.engine.contracts import (
    DEFAULT_STATIC_OUTPUT_PREFIX,
    RiskLevel,
    SnapshotRecord,
    TelemetryFrame,
    format_output_url,
)
from app.engine.cv_detector import DetectedBox

RISK_COLORS_BGR: dict[RiskLevel, tuple[int, int, int]] = {
    "SAFE": (60, 175, 50),
    "CAUTION": (0, 165, 255),
    "CRITICAL": (45, 45, 230),
}

BOX_COLORS_BGR: dict[str, tuple[int, int, int]] = {
    "pedestrian_shoulder": (40, 60, 245),
    "pedestrian": (0, 140, 255),
    "cattle": (210, 60, 210),
    "two_wheeler": (0, 200, 255),
    "heavy_vehicle": (60, 180, 240),
    "traffic_sign": (80, 210, 80),
}


def resolve_ffmpeg_bin(explicit_bin: str | None = None) -> str:
    """Locate ffmpeg executable on PATH or via FFMPEG_BIN."""
    candidates = [
        explicit_bin,
        os.getenv("FFMPEG_BIN"),
        shutil.which("ffmpeg"),
        r"C:\ffmpeg-8.0.1-full_build\bin\ffmpeg.exe",
    ]
    for cand in candidates:
        if cand and Path(cand).is_file():
            return str(cand)
        if cand and shutil.which(cand):
            return cand
    raise FileNotFoundError("ffmpeg executable not found on PATH or FFMPEG_BIN")


def resolve_ffprobe_bin(explicit_bin: str | None = None) -> str:
    """Locate ffprobe executable alongside ffmpeg or on PATH."""
    candidates = [
        explicit_bin,
        os.getenv("FFPROBE_BIN"),
        shutil.which("ffprobe"),
        r"C:\ffmpeg-8.0.1-full_build\bin\ffprobe.exe",
    ]
    for cand in candidates:
        if cand and Path(cand).is_file():
            return str(cand)
        if cand and shutil.which(cand):
            return cand
    raise FileNotFoundError("ffprobe executable not found on PATH or FFPROBE_BIN")


def _draw_pill(
    canvas: np.ndarray,
    text: str,
    origin_xy: tuple[int, int],
    bg_bgr: tuple[int, int, int],
    text_bgr: tuple[int, int, int] = (255, 255, 255),
) -> int:
    """Draw a compact rounded-look status pill and return its right-edge x coordinate."""
    x, y = origin_xy
    font = cv2.FONT_HERSHEY_SIMPLEX
    scale = 0.45
    thickness = 1
    (tw, th), _ = cv2.getTextSize(text, font, scale, thickness)
    pad_x, pad_y = 8, 5
    x2 = x + tw + 2 * pad_x
    y2 = y + th + 2 * pad_y
    cv2.rectangle(canvas, (x, y), (x2, y2), bg_bgr, -1)
    cv2.rectangle(canvas, (x, y), (x2, y2), (230, 230, 230), 1)
    cv2.putText(
        canvas,
        text,
        (x + pad_x, y + pad_y + th),
        font,
        scale,
        text_bgr,
        thickness,
        cv2.LINE_AA,
    )
    return x2 + 8


def draw_hud_overlay(
    frame_bgr: np.ndarray,
    telemetry: TelemetryFrame,
    boxes: Sequence[DetectedBox] = (),
) -> np.ndarray:
    """Render YOLO bounding boxes, speed bar, visibility gauge, and status pills."""
    if frame_bgr is None or not isinstance(frame_bgr, np.ndarray) or frame_bgr.size == 0:
        raise ValueError("frame_bgr must be a non-empty numpy BGR image")

    canvas = frame_bgr.copy()
    height, width = canvas.shape[:2]
    font = cv2.FONT_HERSHEY_SIMPLEX

    # 1. Draw YOLO bounding boxes.
    for box in boxes:
        x1, y1, x2, y2 = box.bbox_xyxy
        color = BOX_COLORS_BGR.get(box.label, (200, 200, 200))
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        tag = f"{box.label} {box.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(tag, font, 0.42, 1)
        label_y1 = max(0, y1 - th - 8)
        cv2.rectangle(canvas, (x1, label_y1), (min(width, x1 + tw + 8), y1), color, -1)
        cv2.putText(
            canvas,
            tag,
            (x1 + 4, max(th + 2, y1 - 4)),
            font,
            0.42,
            (255, 255, 255),
            1,
            cv2.LINE_AA,
        )

    # 2. Top risk banner + telemetry context.
    banner_h = max(34, int(round(height * 0.10)))
    overlay = canvas.copy()
    cv2.rectangle(overlay, (0, 0), (width, banner_h), (18, 22, 28), -1)
    canvas = cv2.addWeighted(overlay, 0.78, canvas, 0.22, 0.0)

    risk_bgr = RISK_COLORS_BGR[telemetry.risk_level]
    badge_w = min(145, max(105, width // 5))
    cv2.rectangle(canvas, (0, 0), (badge_w, banner_h), risk_bgr, -1)
    cv2.putText(
        canvas,
        telemetry.risk_level,
        (12, banner_h - 10),
        font,
        0.62,
        (255, 255, 255),
        2,
        cv2.LINE_AA,
    )

    curve_txt = (
        f"R={int(round(telemetry.curve_radius_m))}m"
        if telemetry.curve_radius_m is not None
        else "STRAIGHT"
    )
    cond_txt = telemetry.condition.upper().replace("_", " ")
    header_info = f"t={telemetry.t_sec:02d}s | {cond_txt} | {curve_txt}"
    cv2.putText(
        canvas,
        header_info,
        (badge_w + 12, banner_h - 11),
        font,
        0.48,
        (235, 240, 245),
        1,
        cv2.LINE_AA,
    )

    # 3. Status pills (FALLBACK ACTIVE, SYNTHETIC GPS, WET/LOW VIS).
    pill_x = 12
    pill_y = banner_h + 8
    if telemetry.fallback_active:
        pill_x = _draw_pill(canvas, "FALLBACK ACTIVE", (pill_x, pill_y), (30, 60, 220))
    if telemetry.synthetic_gps_fallback:
        pill_x = _draw_pill(canvas, "SYNTHETIC GPS", (pill_x, pill_y), (175, 110, 20))
    if telemetry.is_wet_or_low_vis:
        pill_x = _draw_pill(canvas, "WET / LOW VIS", (pill_x, pill_y), (130, 120, 25))

    # 4. Bottom telemetry bar: Speed comparison (left) + Visibility gauge (right).
    panel_h = max(72, int(round(height * 0.21)))
    panel_y1 = height - panel_h
    bottom_overlay = canvas.copy()
    cv2.rectangle(bottom_overlay, (0, panel_y1), (width, height), (14, 18, 24), -1)
    canvas = cv2.addWeighted(bottom_overlay, 0.78, canvas, 0.22, 0.0)

    speed_text = (
        f"ACTUAL {telemetry.actual_speed_kmh:4.1f}  |  "
        f"POSTED {telemetry.posted_speed_kmh:4.1f}  |  "
        f"V_SAFE {telemetry.safe_speed_kmh:4.1f} km/h"
    )
    cv2.putText(
        canvas,
        speed_text,
        (12, panel_y1 + 22),
        font,
        0.45,
        (240, 245, 250),
        1,
        cv2.LINE_AA,
    )

    # Horizontal speed bar scaled up to max(100, posted + 20).
    bar_x1 = 12
    bar_x2 = max(bar_x1 + 120, width // 2 - 12)
    bar_y1 = panel_y1 + 32
    bar_y2 = bar_y1 + 14
    max_scale = max(100.0, telemetry.posted_speed_kmh + 20.0, telemetry.actual_speed_kmh + 10.0)
    bar_w = bar_x2 - bar_x1

    cv2.rectangle(canvas, (bar_x1, bar_y1), (bar_x2, bar_y2), (55, 62, 72), -1)
    safe_px = bar_x1 + int(round(bar_w * min(1.0, telemetry.safe_speed_kmh / max_scale)))
    actual_px = bar_x1 + int(round(bar_w * min(1.0, telemetry.actual_speed_kmh / max_scale)))
    cv2.rectangle(canvas, (bar_x1, bar_y1), (min(actual_px, safe_px), bar_y2), (60, 185, 70), -1)
    if actual_px > safe_px:
        cv2.rectangle(canvas, (safe_px, bar_y1), (actual_px, bar_y2), risk_bgr, -1)
    cv2.line(canvas, (safe_px, bar_y1 - 3), (safe_px, bar_y2 + 3), (255, 255, 255), 2)

    det_str = ", ".join(telemetry.detections[:3]) if telemetry.detections else "none"
    cv2.putText(
        canvas,
        f"Hazards: {det_str}",
        (12, panel_y1 + 64),
        font,
        0.40,
        (205, 212, 220),
        1,
        cv2.LINE_AA,
    )

    # Visibility & CV confidence gauge on bottom-right.
    gauge_x1 = max(bar_x2 + 24, width // 2 + 16)
    gauge_x2 = width - 14
    if gauge_x2 > gauge_x1 + 60:
        cv2.putText(
            canvas,
            f"VIS {telemetry.visibility_score:3d}/100  |  CONF {telemetry.cv_confidence:.2f}",
            (gauge_x1, panel_y1 + 22),
            font,
            0.44,
            (240, 245, 250),
            1,
            cv2.LINE_AA,
        )
        cv2.rectangle(canvas, (gauge_x1, bar_y1), (gauge_x2, bar_y2), (55, 62, 72), -1)
        vis_w = int(round((gauge_x2 - gauge_x1) * (telemetry.visibility_score / 100.0)))
        vis_color = (60, 190, 90) if telemetry.visibility_score >= 60 else (0, 165, 255)
        if telemetry.visibility_score < 40:
            vis_color = (45, 45, 230)
        cv2.rectangle(canvas, (gauge_x1, bar_y1), (gauge_x1 + vis_w, bar_y2), vis_color, -1)
        cv2.putText(
            canvas,
            f"GPS: {telemetry.gps_source.upper()}",
            (gauge_x1, panel_y1 + 64),
            font,
            0.40,
            (180, 215, 235),
            1,
            cv2.LINE_AA,
        )

    return canvas


def save_blackspot_snapshot(
    frame_bgr: np.ndarray,
    *,
    output_dir: str | Path,
    job_id: str,
    blackspot_id: str,
    t_sec: int,
    lat: float,
    lon: float,
    telemetry: TelemetryFrame | None = None,
    boxes: Sequence[DetectedBox] = (),
    static_prefix: str = DEFAULT_STATIC_OUTPUT_PREFIX,
    jpeg_quality: int = 88,
) -> SnapshotRecord:
    """Save a blackspot JPEG snapshot into storage/outputs/ and return SnapshotRecord."""
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    rendered = (
        draw_hud_overlay(frame_bgr, telemetry, boxes=boxes)
        if telemetry is not None
        else frame_bgr
    )
    safe_job = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in job_id)
    safe_bs = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in blackspot_id)
    filename = f"{safe_job}_{safe_bs}_t{int(t_sec):04d}.jpg"
    target_file = out_path / filename

    ok = cv2.imwrite(
        str(target_file),
        rendered,
        [cv2.IMWRITE_JPEG_QUALITY, int(max(40, min(100, jpeg_quality)))],
    )
    if not ok or not target_file.is_file():
        raise RuntimeError(f"Failed to write blackspot snapshot JPEG to {target_file}")

    return SnapshotRecord(
        blackspot_id=blackspot_id,
        t_sec=int(t_sec),
        lat=float(lat),
        lon=float(lon),
        snapshot_path=str(target_file),
        snapshot_url=format_output_url(filename, static_prefix=static_prefix),
    )


def transcode_to_h264(
    raw_mp4_path: str | Path,
    final_mp4_path: str | Path,
    *,
    ffmpeg_bin: str | None = None,
    remove_raw: bool = True,
) -> Path:
    """Re-encode an OpenCV MP4 to browser-compatible H.264 (yuv420p + faststart)."""
    raw_path = Path(raw_mp4_path)
    final_path = Path(final_mp4_path)
    final_path.parent.mkdir(parents=True, exist_ok=True)

    if not raw_path.is_file():
        raise FileNotFoundError(f"Intermediate MP4 not found: {raw_path}")

    ffmpeg_exe = resolve_ffmpeg_bin(ffmpeg_bin)
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        str(raw_path),
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-an",
        str(final_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not final_path.is_file():
        raise RuntimeError(
            f"ffmpeg H.264 transcode failed (code {proc.returncode}): {proc.stderr.strip()}"
        )

    if remove_raw and raw_path.resolve() != final_path.resolve():
        raw_path.unlink(missing_ok=True)

    return final_path
