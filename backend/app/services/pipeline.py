"""End-to-end background audit pipeline orchestrating geo, CV engine, clustering, snapshots, and DB persistence."""

from __future__ import annotations

import logging
import math
import os
import shutil
from pathlib import Path
from typing import Any, Callable, Optional

import cv2

from app import database
from app.services import interventions

logger = logging.getLogger(__name__)

DEFAULT_STORAGE_DIR = Path(__file__).resolve().parent.parent.parent / "storage"
DEFAULT_START_COORDS = (20.2961, 85.8245)
DEFAULT_CURVE_RADIUS_M = 9999.0
_VALID_RISK_LEVELS = ("SAFE", "CAUTION", "CRITICAL")


def get_storage_dir() -> Path:
    """Resolve active storage directory (honoring VEGA_STORAGE_DIR) and ensure subdirs exist."""
    override = os.getenv("VEGA_STORAGE_DIR")
    storage_dir = Path(override) if override else DEFAULT_STORAGE_DIR
    (storage_dir / "uploads").mkdir(parents=True, exist_ok=True)
    (storage_dir / "outputs").mkdir(parents=True, exist_ok=True)
    return storage_dir


def _is_stub_only() -> bool:
    return os.getenv("VEGA_PIPELINE_STUB_ONLY") == "1"


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r_earth_km = 6371.0088
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lam = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lam / 2.0) ** 2
    )
    return 2.0 * r_earth_km * math.asin(min(1.0, math.sqrt(a)))


def _probe_video_duration(video_path: str) -> int:
    """Open a video with OpenCV, verify readability, and return integer duration in seconds."""
    path_str = str(video_path)
    if not Path(path_str).is_file():
        raise ValueError(f"Invalid or unreadable video file: {video_path}")

    cap = cv2.VideoCapture(path_str)
    try:
        if not cap.isOpened():
            raise ValueError(f"Invalid or unreadable video file: {video_path}")
        frame_count = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        if not math.isfinite(frame_count) or frame_count <= 0:
            raise ValueError(f"Invalid or unreadable video file: {video_path}")
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        if not math.isfinite(fps) or fps <= 0.0:
            fps = 10.0
        return max(1, int(round(frame_count / fps)))
    finally:
        cap.release()


def extract_blackspot_snapshots(
    video_path: str,
    job_id: str,
    blackspots: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Extract midpoint JPEG frames for each blackspot into storage/outputs/."""
    if not blackspots:
        return blackspots

    outputs_dir = get_storage_dir() / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            for bs in blackspots:
                bs["snapshot_url"] = None
            return blackspots

        for idx, bs in enumerate(blackspots, start=1):
            bs_id = str(bs.get("blackspot_id") or f"bs_{idx:02d}")
            try:
                start_sec = float(bs.get("start_sec", 0))
                end_sec = float(bs.get("end_sec", start_sec))
                mid_ms = ((start_sec + end_sec) / 2.0) * 1000.0

                cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, mid_ms))
                ok, frame = cap.read()
                if not ok or frame is None:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, frame = cap.read()
                if not ok or frame is None:
                    bs["snapshot_url"] = None
                    continue

                filename = f"{job_id}_{bs_id}.jpg"
                out_path = outputs_dir / filename
                written = cv2.imwrite(str(out_path), frame)
                if written and out_path.is_file():
                    bs["snapshot_url"] = f"/static/outputs/{filename}"
                else:
                    bs["snapshot_url"] = None
            except Exception:
                logger.warning(
                    "Snapshot extraction failed for job_id=%s blackspot_id=%s",
                    job_id,
                    bs_id,
                    exc_info=True,
                )
                bs["snapshot_url"] = None
    finally:
        cap.release()

    return blackspots


def _normalize_geo_point(
    pt: dict[str, Any],
    idx: int,
    default_synthetic_gps_fallback: bool,
    default_is_wet_or_low_vis: bool = False,
) -> dict[str, Any]:
    """Normalize a Tanishq geo_timeline dict (time_sec/t_sec) into GeoTimelinePoint shape."""
    t_raw = pt.get("t_sec", pt.get("time_sec", idx))
    return {
        "t_sec": int(round(float(t_raw))),
        "lat": float(pt.get("lat", DEFAULT_START_COORDS[0])),
        "lon": float(pt.get("lon", DEFAULT_START_COORDS[1])),
        "actual_speed_kmh": float(pt.get("actual_speed_kmh", pt.get("speed_kmh", 0.0))),
        "posted_speed_kmh": float(pt.get("posted_speed_kmh", 60.0)),
        "curve_radius_m": _normalize_curve_radius(pt.get("curve_radius_m")),
        "is_wet_or_low_vis": bool(pt.get("is_wet_or_low_vis", default_is_wet_or_low_vis)),
        "synthetic_gps_fallback": bool(
            pt.get("synthetic_gps_fallback", default_synthetic_gps_fallback)
        ),
    }


def _resolve_corridor_endpoints(
    corridor_id: Optional[str],
    start_coords: Optional[list[float]],
    end_coords: Optional[list[float]],
) -> tuple[float, float, float, float]:
    """Resolve start/end coordinates from explicit args, corridor_id, or defaults."""
    if start_coords and len(start_coords) == 2 and end_coords and len(end_coords) == 2:
        return (
            float(start_coords[0]),
            float(start_coords[1]),
            float(end_coords[0]),
            float(end_coords[1]),
        )

    if corridor_id:
        try:
            from app.routes.geo import get_corridor_by_id

            corridor = get_corridor_by_id(corridor_id)
            if corridor is not None:
                return (
                    float(corridor.start_lat),
                    float(corridor.start_lon),
                    float(corridor.end_lat),
                    float(corridor.end_lon),
                )
        except Exception as exc:
            logger.warning("Failed to resolve corridor_id=%s (%s)", corridor_id, exc)

    if start_coords and len(start_coords) == 2:
        start_lat, start_lon = float(start_coords[0]), float(start_coords[1])
    else:
        start_lat, start_lon = DEFAULT_START_COORDS

    if end_coords and len(end_coords) == 2:
        end_lat, end_lon = float(end_coords[0]), float(end_coords[1])
    else:
        end_lat, end_lon = start_lat + 0.012, start_lon + 0.010

    return start_lat, start_lon, end_lat, end_lon


def _run_geo_stage(
    video_path: str,
    gps_path: Optional[str],
    corridor_id: Optional[str],
    assumed_speed_kmh: float,
    duration_sec: int,
    start_coords: Optional[list[float]] = None,
    end_coords: Optional[list[float]] = None,
    is_wet_or_low_vis: bool = False,
) -> tuple[dict[str, Any], str, bool]:
    """Build geo timeline via Tanishq's app.geo.gps_matcher, or deterministic stub fallback."""
    start_lat, start_lon, end_lat, end_lon = _resolve_corridor_endpoints(
        corridor_id, start_coords, end_coords
    )

    if not _is_stub_only():
        try:
            from app.geo import gps_matcher

            raw_points: list[dict[str, Any]] = []
            is_synthetic = gps_path is None
            if gps_path:
                raw_points = gps_matcher.parse_gps_file(gps_path)
                if not raw_points:
                    is_synthetic = True
            if not raw_points:
                raw_points = gps_matcher.generate_synthetic_gps(
                    start_lat,
                    start_lon,
                    end_lat,
                    end_lon,
                    assumed_speed_kmh=assumed_speed_kmh,
                )

            geo_points = gps_matcher.build_geo_timeline(
                raw_points,
                is_synthetic=is_synthetic,
                is_wet_or_low_vis=is_wet_or_low_vis,
            )
            if isinstance(geo_points, list) and geo_points:
                normalized_points = [
                    _normalize_geo_point(
                        pt,
                        idx,
                        is_synthetic,
                        default_is_wet_or_low_vis=is_wet_or_low_vis,
                    )
                    for idx, pt in enumerate(geo_points)
                ]
                gps_source = "interpolated" if is_synthetic else "real"
                geo_payload: dict[str, Any] = {
                    "gps_source": gps_source,
                    "synthetic_gps_fallback": is_synthetic,
                    "is_wet_or_low_vis": bool(
                        is_wet_or_low_vis
                        or any(p["is_wet_or_low_vis"] for p in normalized_points)
                    ),
                    "timeline": normalized_points,
                }
                return geo_payload, gps_source, is_synthetic
        except (ImportError, AttributeError, TypeError) as exc:
            logger.warning("Using geo stub fallback (%s)", exc)

    n_points = max(2, min(60, int(duration_sec)))
    gps_source = "real" if gps_path else "interpolated"
    synthetic_gps_fallback = gps_path is None
    mid_start = n_points // 3
    mid_end = max(mid_start + 1, (2 * n_points) // 3)
    posted_speed_kmh = 60.0

    points: list[dict[str, Any]] = []
    for i in range(n_points):
        frac = i / max(1, n_points - 1)
        lat = round(start_lat + (end_lat - start_lat) * frac, 6)
        lon = round(start_lon + (end_lon - start_lon) * frac, 6)
        in_curve = mid_start <= i < mid_end
        if in_curve:
            curve_radius_m = 115.0
            actual_speed_kmh = max(float(assumed_speed_kmh), 72.0)
        else:
            curve_radius_m = 850.0
            actual_speed_kmh = max(20.0, min(float(assumed_speed_kmh), 58.0))

        points.append(
            {
                "t_sec": i,
                "lat": lat,
                "lon": lon,
                "actual_speed_kmh": round(actual_speed_kmh, 2),
                "posted_speed_kmh": posted_speed_kmh,
                "curve_radius_m": curve_radius_m,
                "is_wet_or_low_vis": bool(is_wet_or_low_vis),
                "synthetic_gps_fallback": synthetic_gps_fallback,
            }
        )

    geo_payload: dict[str, Any] = {
        "gps_source": gps_source,
        "synthetic_gps_fallback": synthetic_gps_fallback,
        "is_wet_or_low_vis": bool(is_wet_or_low_vis),
        "timeline": points,
    }
    return geo_payload, gps_source, synthetic_gps_fallback


def _normalize_curve_radius(raw_value: Any) -> float:
    """Coerce None, non-finite, or non-positive curve_radius_m to 9999.0."""
    if raw_value is None:
        return DEFAULT_CURVE_RADIUS_M
    try:
        val = float(raw_value)
    except (TypeError, ValueError):
        return DEFAULT_CURVE_RADIUS_M
    if not math.isfinite(val) or val <= 0.0:
        return DEFAULT_CURVE_RADIUS_M
    return val


def _normalize_timeline_point(
    pt: dict[str, Any],
    default_synthetic_gps_fallback: bool = False,
) -> dict[str, Any]:
    """Normalize a single engine or stub timeline point to match schemas.TimelinePoint."""
    risk_raw = str(pt.get("risk_level") or "SAFE").upper()
    risk_level = risk_raw if risk_raw in _VALID_RISK_LEVELS else "SAFE"

    raw_detections = pt.get("detections")
    detections = (
        [str(d) for d in raw_detections]
        if isinstance(raw_detections, (list, tuple))
        else []
    )

    return {
        "t_sec": int(pt.get("t_sec", 0)),
        "lat": float(pt.get("lat", DEFAULT_START_COORDS[0])),
        "lon": float(pt.get("lon", DEFAULT_START_COORDS[1])),
        "actual_speed_kmh": float(pt.get("actual_speed_kmh", 0.0)),
        "posted_speed_kmh": float(pt.get("posted_speed_kmh", 60.0)),
        "safe_speed_kmh": float(pt.get("safe_speed_kmh", 60.0)),
        "curve_radius_m": _normalize_curve_radius(pt.get("curve_radius_m")),
        "visibility_score": int(pt.get("visibility_score", 80)),
        "condition": str(pt.get("condition") or "day"),
        "cv_confidence": float(pt.get("cv_confidence", 0.0)),
        "fallback_active": bool(pt.get("fallback_active", False)),
        "is_wet_or_low_vis": bool(pt.get("is_wet_or_low_vis", False)),
        "synthetic_gps_fallback": bool(
            pt.get("synthetic_gps_fallback", default_synthetic_gps_fallback)
        ),
        "detections": detections,
        "risk_level": risk_level,
    }


def _normalize_summary(
    raw_summary: dict[str, Any],
    timeline: list[dict[str, Any]],
    synthetic_gps_fallback: bool,
) -> dict[str, Any]:
    """Ensure summary dict contains all TelemetrySummary fields with clean types."""
    duration_sec = int(raw_summary.get("duration_sec", len(timeline)))
    return {
        "distance_km": float(raw_summary.get("distance_km", 0.0)),
        "duration_sec": duration_sec,
        "avg_actual_speed_kmh": float(raw_summary.get("avg_actual_speed_kmh", 0.0)),
        "avg_safe_speed_kmh": float(raw_summary.get("avg_safe_speed_kmh", 0.0)),
        "critical_seconds": int(raw_summary.get("critical_seconds", 0)),
        "safety_score": int(raw_summary.get("safety_score", 100)),
        "fallback_triggered_pct": float(raw_summary.get("fallback_triggered_pct", 0.0)),
        "synthetic_gps_fallback": bool(
            raw_summary.get("synthetic_gps_fallback", synthetic_gps_fallback)
        ),
    }


def _ensure_annotated_video(
    src_video_path: str,
    annotated_path: Path,
    candidate_video_path: Optional[str] = None,
) -> None:
    """Guarantee outputs/{job_id}_annotated.mp4 exists by copying engine output or source."""
    if annotated_path.is_file() and annotated_path.stat().st_size > 0:
        return
    if candidate_video_path:
        candidate = Path(candidate_video_path)
        if candidate.is_file() and candidate.resolve() != annotated_path.resolve():
            shutil.copy2(str(candidate), str(annotated_path))
            return
    shutil.copy2(str(src_video_path), str(annotated_path))


def _build_stub_engine_output(
    geo_payload: dict[str, Any],
    synthetic_gps_fallback: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Build deterministic contract-compliant timeline & summary when engine is stubbed."""
    raw_points = geo_payload.get("timeline") or geo_payload.get("points") or []
    timeline: list[dict[str, Any]] = []
    for pt in raw_points:
        actual = float(pt.get("actual_speed_kmh", 0.0))
        posted = float(pt.get("posted_speed_kmh", 60.0))
        radius = _normalize_curve_radius(pt.get("curve_radius_m"))
        is_wet = bool(pt.get("is_wet_or_low_vis", geo_payload.get("is_wet_or_low_vis", False)))

        safe = min(posted, 48.0) if radius <= 150.0 else posted
        if is_wet:
            safe = max(20.0, safe - 8.0)

        excess = actual - safe
        if excess > 10.0:
            risk_level = "CRITICAL"
        elif excess > 0.0:
            risk_level = "CAUTION"
        else:
            risk_level = "SAFE"

        detections = ["sharp_curve"] if radius <= 150.0 else []
        timeline.append(
            {
                "t_sec": int(pt.get("t_sec", len(timeline))),
                "lat": float(pt.get("lat", DEFAULT_START_COORDS[0])),
                "lon": float(pt.get("lon", DEFAULT_START_COORDS[1])),
                "actual_speed_kmh": round(actual, 2),
                "posted_speed_kmh": round(posted, 2),
                "safe_speed_kmh": round(safe, 2),
                "curve_radius_m": radius,
                "visibility_score": 55 if is_wet else 82,
                "condition": "rain_low_vis" if is_wet else "day",
                "cv_confidence": 0.65 if is_wet else 0.86,
                "fallback_active": False,
                "synthetic_gps_fallback": bool(
                    pt.get("synthetic_gps_fallback", synthetic_gps_fallback)
                ),
                "detections": detections,
                "risk_level": risk_level,
            }
        )

    distance_km = 0.0
    for prev_pt, curr_pt in zip(timeline, timeline[1:]):
        distance_km += _haversine_km(
            prev_pt["lat"], prev_pt["lon"], curr_pt["lat"], curr_pt["lon"]
        )

    count = max(1, len(timeline))
    avg_actual = sum(p["actual_speed_kmh"] for p in timeline) / count
    avg_safe = sum(p["safe_speed_kmh"] for p in timeline) / count
    critical_seconds = sum(1 for p in timeline if p["risk_level"] == "CRITICAL")
    fallback_count = sum(1 for p in timeline if p["fallback_active"])
    critical_ratio = critical_seconds / count
    safety_score = max(0, min(100, int(round(100.0 - critical_ratio * 60.0))))

    summary = {
        "distance_km": round(distance_km, 3),
        "duration_sec": len(timeline),
        "avg_actual_speed_kmh": round(avg_actual, 2),
        "avg_safe_speed_kmh": round(avg_safe, 2),
        "critical_seconds": critical_seconds,
        "safety_score": safety_score,
        "fallback_triggered_pct": round((fallback_count / count) * 100.0, 1),
        "synthetic_gps_fallback": synthetic_gps_fallback,
    }
    return timeline, summary


def _run_engine_stage(
    job_id: str,
    video_path: str,
    geo_payload: dict[str, Any],
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], str]:
    """Run Yash's analyze_video engine (with ffmpeg-less retry) or stub fallback."""
    outputs_dir = get_storage_dir() / "outputs"
    outputs_dir.mkdir(parents=True, exist_ok=True)
    annotated_path = outputs_dir / f"{job_id}_annotated.mp4"
    video_url = f"/static/outputs/{job_id}_annotated.mp4"
    synthetic_flag = bool(geo_payload.get("synthetic_gps_fallback", False))

    raw_timeline: Optional[list[dict[str, Any]]] = None
    raw_summary: Optional[dict[str, Any]] = None
    engine_video_path: Optional[str] = None

    if not _is_stub_only():
        try:
            from app.engine.analyzer import analyze_video

            is_wet_flag = bool(geo_payload.get("is_wet_or_low_vis", False))
            try:
                result = analyze_video(
                    video_path=video_path,
                    geo_timeline=geo_payload,
                    output_dir=outputs_dir,
                    job_id=job_id,
                    is_wet_or_low_vis=is_wet_flag,
                    progress_callback=progress_cb,
                )
            except FileNotFoundError as exc:
                if "ffmpeg" not in str(exc).lower():
                    raise
                logger.warning("ffmpeg not available; retrying analyze_video with render_video=False")
                result = analyze_video(
                    video_path=video_path,
                    geo_timeline=geo_payload,
                    output_dir=outputs_dir,
                    job_id=job_id,
                    is_wet_or_low_vis=is_wet_flag,
                    render_video=False,
                    progress_callback=progress_cb,
                )
                shutil.copy2(str(video_path), str(annotated_path))

            result_dict = result.to_dict() if hasattr(result, "to_dict") else dict(result)
            raw_timeline = list(result_dict.get("timeline", []))
            raw_summary = dict(result_dict.get("summary", {}))
            synthetic_flag = bool(result_dict.get("synthetic_gps_fallback", synthetic_flag))
            engine_video_path = result_dict.get("video_path")
        except ImportError as exc:
            logger.info("Engine unavailable (%s); using stub fallback", exc)

    if raw_timeline is None or raw_summary is None:
        raw_timeline, raw_summary = _build_stub_engine_output(geo_payload, synthetic_flag)

    _ensure_annotated_video(video_path, annotated_path, candidate_video_path=engine_video_path)

    timeline = [
        _normalize_timeline_point(pt, default_synthetic_gps_fallback=synthetic_flag)
        for pt in raw_timeline
    ]
    summary = _normalize_summary(raw_summary, timeline, synthetic_flag)
    return timeline, summary, video_url


def _classify_cause(run: list[dict[str, Any]]) -> str:
    has_curve = any(_normalize_curve_radius(p.get("curve_radius_m")) <= 250.0 for p in run)
    has_night = any(
        any(k in str(p.get("condition") or "").lower() for k in ("night", "glare", "dark"))
        for p in run
    )
    has_rain = any(
        "rain" in str(p.get("condition") or "").lower() or int(p.get("visibility_score", 100)) < 50
        for p in run
    )
    if has_curve and has_night:
        return "SHARP_CURVE_AND_NIGHT_GLARE"
    if has_curve:
        return "SHARP_CURVE_OVERSPEED"
    if has_night:
        return "NIGHT_GLARE_LOW_VISIBILITY"
    if has_rain:
        return "RAIN_LOW_VISIBILITY"
    return "SPEED_EXCESS"


def _classify_severity(peak_excess: float) -> str:
    if peak_excess >= 20.0:
        return "CRITICAL"
    if peak_excess >= 12.0:
        return "HIGH"
    if peak_excess >= 5.0:
        return "MEDIUM"
    return "LOW"


def _build_segments_and_center(
    timeline: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[float]]:
    if not timeline:
        return [], [DEFAULT_START_COORDS[0], DEFAULT_START_COORDS[1]]

    avg_lat = sum(float(p["lat"]) for p in timeline) / len(timeline)
    avg_lon = sum(float(p["lon"]) for p in timeline) / len(timeline)
    center = [round(avg_lat, 6), round(avg_lon, 6)]

    if len(timeline) == 1:
        pt = timeline[0]
        return (
            [
                {
                    "coords": [[pt["lat"], pt["lon"]], [pt["lat"], pt["lon"]]],
                    "risk_level": pt["risk_level"],
                    "t_sec": int(pt["t_sec"]),
                }
            ],
            center,
        )

    segments: list[dict[str, Any]] = []
    for prev_pt, curr_pt in zip(timeline, timeline[1:]):
        pair_levels = (prev_pt["risk_level"], curr_pt["risk_level"])
        if "CRITICAL" in pair_levels:
            seg_risk = "CRITICAL"
        elif "CAUTION" in pair_levels:
            seg_risk = "CAUTION"
        else:
            seg_risk = "SAFE"
        segments.append(
            {
                "coords": [
                    [prev_pt["lat"], prev_pt["lon"]],
                    [curr_pt["lat"], curr_pt["lon"]],
                ],
                "risk_level": seg_risk,
                "t_sec": int(curr_pt["t_sec"]),
            }
        )
    return segments, center


_VALID_SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


def _normalize_blackspot(bs: dict[str, Any], idx: int) -> dict[str, Any]:
    """Normalize Tanishq aggregator output into exact schemas.BlackspotItem keys."""
    start_sec = int(bs.get("start_sec", 0))
    end_sec = int(bs.get("end_sec", start_sec))
    peak_excess = round(
        max(
            0.0,
            float(bs.get("peak_speed_excess_kmh", bs.get("peak_excess_kmh", 0.0))),
        ),
        2,
    )
    primary_cause = str(bs.get("primary_cause") or "SPEED_EXCESS")
    sev_raw = str(bs.get("severity") or "MEDIUM").upper()
    severity = sev_raw if sev_raw in _VALID_SEVERITIES else "MEDIUM"
    description = str(
        bs.get("description")
        or (
            f"{primary_cause.replace('_', ' ').title()} from {start_sec}s to {end_sec}s "
            f"(peak excess +{peak_excess:.1f} km/h over safe speed)."
        )
    )
    return {
        "blackspot_id": str(bs.get("blackspot_id") or bs.get("id") or f"bs_{idx:02d}"),
        "lat": float(bs.get("lat", DEFAULT_START_COORDS[0])),
        "lon": float(bs.get("lon", DEFAULT_START_COORDS[1])),
        "start_sec": start_sec,
        "end_sec": end_sec,
        "peak_speed_excess_kmh": peak_excess,
        "primary_cause": primary_cause,
        "severity": severity,
        "description": description,
        "snapshot_url": bs.get("snapshot_url"),
    }


def _run_clustering_stage(
    timeline: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[float]]:
    """Build map segments, center, and clustered blackspots (using app.geo.aggregator if present)."""
    segments, center = _build_segments_and_center(timeline)

    if not _is_stub_only():
        try:
            from app.geo import aggregator

            cluster_fn = getattr(aggregator, "aggregate_blackspots", None) or getattr(
                aggregator, "cluster_blackspots", None
            )
            if callable(cluster_fn):
                adapted_timeline = [
                    {
                        **pt,
                        "time_sec": int(pt.get("t_sec", pt.get("time_sec", idx))),
                        "hazards": list(pt.get("detections") or pt.get("hazards") or []),
                    }
                    for idx, pt in enumerate(timeline)
                ]
                res = cluster_fn(adapted_timeline)
                if isinstance(res, tuple) and len(res) == 3:
                    seg_out, bs_out, ctr_out = res
                    return (
                        seg_out,
                        [_normalize_blackspot(bs, i) for i, bs in enumerate(bs_out, start=1)],
                        ctr_out,
                    )
                if isinstance(res, list):
                    return (
                        segments,
                        [_normalize_blackspot(bs, i) for i, bs in enumerate(res, start=1)],
                        center,
                    )
        except (ImportError, AttributeError, TypeError) as exc:
            logger.warning("Using clustering stub fallback (%s)", exc)

    runs: list[list[dict[str, Any]]] = []
    current_run: list[dict[str, Any]] = []
    for pt in timeline:
        is_risky = pt["risk_level"] == "CRITICAL" or (
            float(pt["actual_speed_kmh"]) > float(pt["safe_speed_kmh"]) + 10.0
        )
        if is_risky:
            current_run.append(pt)
        elif current_run:
            runs.append(current_run)
            current_run = []
    if current_run:
        runs.append(current_run)

    blackspots: list[dict[str, Any]] = []
    for idx, run in enumerate(runs, start=1):
        peak_pt = max(
            run,
            key=lambda p: float(p["actual_speed_kmh"]) - float(p["safe_speed_kmh"]),
        )
        peak_excess = round(
            max(0.0, float(peak_pt["actual_speed_kmh"]) - float(peak_pt["safe_speed_kmh"])),
            2,
        )
        primary_cause = _classify_cause(run)
        severity = _classify_severity(peak_excess)
        start_sec = int(run[0]["t_sec"])
        end_sec = int(run[-1]["t_sec"])
        blackspots.append(
            {
                "blackspot_id": f"bs_{idx:02d}",
                "lat": float(peak_pt["lat"]),
                "lon": float(peak_pt["lon"]),
                "start_sec": start_sec,
                "end_sec": end_sec,
                "peak_speed_excess_kmh": peak_excess,
                "primary_cause": primary_cause,
                "severity": severity,
                "description": (
                    f"{primary_cause.replace('_', ' ').title()} from {start_sec}s to {end_sec}s "
                    f"(peak excess +{peak_excess:.1f} km/h over safe speed)."
                ),
                "snapshot_url": None,
            }
        )

    return segments, blackspots, center


def run_audit_pipeline(
    job_id: str,
    title: str,
    video_path: str,
    gps_path: Optional[str] = None,
    corridor_id: Optional[str] = None,
    assumed_speed_kmh: float = 65.0,
    is_wet_or_low_vis: bool = False,
    start_coords: Optional[list[float]] = None,
    end_coords: Optional[list[float]] = None,
) -> None:
    """Execute the full audit pipeline in the background without raising unhandled errors."""
    try:
        database.update_audit_status(
            job_id, "processing", 10, "Extracting GPS & Road Geometry"
        )
        duration_sec = _probe_video_duration(video_path)
        geo_payload, gps_source, synthetic_gps_fallback = _run_geo_stage(
            video_path=video_path,
            gps_path=gps_path,
            corridor_id=corridor_id,
            assumed_speed_kmh=assumed_speed_kmh,
            duration_sec=duration_sec,
            start_coords=start_coords,
            end_coords=end_coords,
            is_wet_or_low_vis=is_wet_or_low_vis,
        )

        database.update_audit_status(
            job_id, "processing", 40, "Running CV Visibility & Safe Speed Engine"
        )

        def _progress_cb(pct: int, step: str) -> None:
            clamped = max(40, min(79, int(pct)))
            database.update_audit_status(job_id, "processing", clamped, step)

        timeline, summary, video_url = _run_engine_stage(
            job_id=job_id,
            video_path=video_path,
            geo_payload=geo_payload,
            progress_cb=_progress_cb,
        )

        database.update_audit_status(
            job_id, "processing", 80, "Clustering Blackspots & Extracting Snapshots"
        )
        segments, blackspots, center = _run_clustering_stage(timeline)
        blackspots = extract_blackspot_snapshots(video_path, job_id, blackspots)

        database.update_audit_status(
            job_id, "processing", 90, "Computing Low-Cost Interventions"
        )
        interventions.recommend_interventions(job_id, blackspots)
        effective_wet = bool(
            geo_payload.get("is_wet_or_low_vis", is_wet_or_low_vis)
            or any(bool(pt.get("is_wet_or_low_vis")) for pt in timeline)
        )
        database.save_audit_results(
            job_id=job_id,
            video_url=video_url,
            gps_source=gps_source,
            synthetic_gps_fallback=synthetic_gps_fallback,
            summary=summary,
            timeline=timeline,
            segments=segments,
            center=center,
            blackspots=blackspots,
            is_wet_or_low_vis=effective_wet,
        )

        database.update_audit_status(job_id, "completed", 100, "Audit Complete")
    except Exception as exc:
        logger.exception("Audit pipeline failed for job_id=%s (title=%s)", job_id, title)
        database.update_audit_status(
            job_id,
            "failed",
            0,
            "Pipeline Failed",
            error=str(exc),
        )
