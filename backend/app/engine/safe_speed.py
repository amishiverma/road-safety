"""Physics-based Safe Operating Speed Engine (IRC curvature + SSD + fallback).

Pure Python module with zero FastAPI/SQLite dependencies.
Implements:
- IRC Curve Safe Speed: V = 3.6 * sqrt(g * R * (e + f))
- Stopping Sight Distance (SSD) Safe Speed: D_vis = v * t_r + v^2 / (2 * g * mu)
- VRU / cattle / heavy vehicle / unmarked junction friction multipliers
- Honest CV failure-mode fallback (cv_confidence < 0.45) using conservative
  OSM geometry + weather penalty
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

from app.engine.contracts import (
    GeoTimelinePoint,
    GpsSource,
    NormalizedGeoTimeline,
    RiskLevel,
    RoadCondition,
    TelemetryFrame,
    TelemetrySummary,
)

GRAVITY_MPS2 = 9.81
SUPERELEVATION_E = 0.07
SIDE_FRICTION_DRY = 0.15
SIDE_FRICTION_WET = 0.10

REACTION_TIME_SEC = 2.5
BRAKING_MU_DRY = 0.35
BRAKING_MU_WET = 0.25

SSD_MIN_METERS = 20.0
SSD_MAX_METERS = 180.0

CV_CONFIDENCE_FALLBACK_THRESHOLD = 0.45
FALLBACK_WEATHER_FACTOR = 0.85
MIN_SAFE_SPEED_KMH = 15.0
CRITICAL_EXCESS_KMH = 10.0
MIN_HAZARD_MULTIPLIER = 0.50

# Deduplicated per-category multipliers for road hazards and missing signage.
HAZARD_CATEGORY_MULTIPLIERS: dict[str, tuple[str, float]] = {
    "pedestrian": ("vru_pedestrian", 0.75),
    "pedestrian_shoulder": ("vru_pedestrian", 0.75),
    "cattle": ("animal", 0.65),
    "animal": ("animal", 0.65),
    "two_wheeler": ("two_wheeler", 0.85),
    "heavy_vehicle": ("heavy_vehicle", 0.90),
    "no_sign_warning": ("signage", 0.85),
}


@dataclass(frozen=True, slots=True)
class SafeSpeedEvaluation:
    """Detailed physics evaluation for a single timeline second."""

    safe_speed_kmh: float
    curve_safe_speed_kmh: float | None
    sight_safe_speed_kmh: float
    hazard_multiplier: float
    fallback_active: bool
    risk_level: RiskLevel
    is_wet_effective: bool


def _is_wet_condition(condition: RoadCondition, is_wet_or_low_vis: bool) -> bool:
    """Determine whether wet/low-friction IRC constants apply."""
    return bool(is_wet_or_low_vis) or condition == "rain_low_vis"


def compute_curve_safe_speed_kmh(
    curve_radius_m: float | None,
    *,
    is_wet: bool = False,
    superelevation: float = SUPERELEVATION_E,
) -> float | None:
    """Compute IRC horizontal curve safe speed V = 3.6 * sqrt(g * R * (e + f)).

    Returns None if curve_radius_m is missing, non-positive, or non-finite.
    """
    if curve_radius_m is None:
        return None
    try:
        radius = float(curve_radius_m)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(radius) or radius <= 0.0:
        return None

    side_friction = SIDE_FRICTION_WET if is_wet else SIDE_FRICTION_DRY
    v_mps = math.sqrt(GRAVITY_MPS2 * radius * (superelevation + side_friction))
    return 3.6 * v_mps


def visibility_score_to_ssd_m(visibility_score: float) -> float:
    """Map visibility_score [0, 100] linearly to Stopping Sight Distance [20m, 180m]."""
    score = 0.0 if not math.isfinite(visibility_score) else max(0.0, min(100.0, float(visibility_score)))
    span = SSD_MAX_METERS - SSD_MIN_METERS
    return SSD_MIN_METERS + (score / 100.0) * span


def compute_sight_distance_safe_speed_kmh(
    visibility_score: float,
    *,
    is_wet: bool = False,
    reaction_time_sec: float = REACTION_TIME_SEC,
) -> float:
    """Solve D_vis = v * t_r + v^2 / (2 * g * mu) for maximum safe speed (km/h)."""
    d_vis = visibility_score_to_ssd_m(visibility_score)
    mu = BRAKING_MU_WET if is_wet else BRAKING_MU_DRY
    g_mu = GRAVITY_MPS2 * mu
    v_mps = g_mu * (-reaction_time_sec + math.sqrt(reaction_time_sec ** 2 + (2.0 * d_vis) / g_mu))
    return max(0.0, 3.6 * v_mps)


def compute_hazard_multiplier(detections: Iterable[str]) -> float:
    """Combine deduplicated category friction multipliers for detected hazards."""
    category_min: dict[str, float] = {}
    for det in detections:
        key = str(det).strip().lower()
        mapping = HAZARD_CATEGORY_MULTIPLIERS.get(key)
        if mapping is None:
            continue
        category, factor = mapping
        prev = category_min.get(category)
        if prev is None or factor < prev:
            category_min[category] = factor

    multiplier = 1.0
    for factor in category_min.values():
        multiplier *= factor
    return max(MIN_HAZARD_MULTIPLIER, multiplier)


def classify_risk_level(actual_speed_kmh: float, safe_speed_kmh: float) -> RiskLevel:
    """Classify frame risk relative to safe operating speed."""
    excess = actual_speed_kmh - safe_speed_kmh
    if excess > CRITICAL_EXCESS_KMH:
        return "CRITICAL"
    if excess > 0.0:
        return "CAUTION"
    return "SAFE"


def evaluate_safe_speed(
    *,
    actual_speed_kmh: float,
    posted_speed_kmh: float,
    curve_radius_m: float | None,
    visibility_score: int | float,
    condition: RoadCondition,
    cv_confidence: float,
    detections: Sequence[str] = (),
    is_wet_or_low_vis: bool = False,
) -> SafeSpeedEvaluation:
    """Compute dynamic V_safe, fallback state, and risk level for one frame."""
    conf = 0.0 if not math.isfinite(cv_confidence) else max(0.0, min(1.0, float(cv_confidence)))
    fallback_active = conf < CV_CONFIDENCE_FALLBACK_THRESHOLD
    wet_effective = _is_wet_condition(condition, is_wet_or_low_vis)

    v_curve = compute_curve_safe_speed_kmh(curve_radius_m, is_wet=wet_effective)
    v_vis = compute_sight_distance_safe_speed_kmh(visibility_score, is_wet=wet_effective)
    hazard_mult = compute_hazard_multiplier(detections)

    candidates = [float(posted_speed_kmh), v_vis]
    if v_curve is not None:
        candidates.append(v_curve)

    base_safe = min(candidates)
    hazard_adjusted = base_safe * hazard_mult

    if fallback_active:
        # In degraded CV conditions, strictly cap by conservative OSM geometry + weather penalty.
        conservative_wet = wet_effective or condition in ("night_glare", "rain_low_vis")
        conservative_curve = compute_curve_safe_speed_kmh(curve_radius_m, is_wet=True)
        geo_cap = float(posted_speed_kmh)
        if conservative_curve is not None:
            geo_cap = min(geo_cap, conservative_curve)
        weather_mult = FALLBACK_WEATHER_FACTOR if conservative_wet else 0.90
        fallback_cap = geo_cap * weather_mult
        raw_safe = min(fallback_cap, hazard_adjusted)
    else:
        raw_safe = hazard_adjusted

    final_safe = round(max(MIN_SAFE_SPEED_KMH, min(float(posted_speed_kmh), raw_safe)), 1)
    risk_level = classify_risk_level(float(actual_speed_kmh), final_safe)

    return SafeSpeedEvaluation(
        safe_speed_kmh=final_safe,
        curve_safe_speed_kmh=None if v_curve is None else round(v_curve, 1),
        sight_safe_speed_kmh=round(v_vis, 1),
        hazard_multiplier=round(hazard_mult, 3),
        fallback_active=fallback_active,
        risk_level=risk_level,
        is_wet_effective=wet_effective,
    )


def evaluate_timeline_point(
    point: GeoTimelinePoint,
    *,
    visibility_score: int | float,
    condition: RoadCondition,
    cv_confidence: float,
    detections: Sequence[str] = (),
    is_wet_or_low_vis: bool = False,
    synthetic_gps_fallback: bool = False,
    gps_source: GpsSource = "real",
) -> TelemetryFrame:
    """Evaluate a GeoTimelinePoint + CV observation into a TelemetryFrame."""
    point_wet = is_wet_or_low_vis if point.is_wet_or_low_vis is None else point.is_wet_or_low_vis
    point_synth = (
        synthetic_gps_fallback
        if point.synthetic_gps_fallback is None
        else point.synthetic_gps_fallback
    )
    point_gps_src: GpsSource = gps_source if point.gps_source is None else point.gps_source

    ev = evaluate_safe_speed(
        actual_speed_kmh=point.actual_speed_kmh,
        posted_speed_kmh=point.posted_speed_kmh,
        curve_radius_m=point.curve_radius_m,
        visibility_score=visibility_score,
        condition=condition,
        cv_confidence=cv_confidence,
        detections=detections,
        is_wet_or_low_vis=point_wet,
    )

    vis_int = int(round(max(0.0, min(100.0, float(visibility_score)))))
    conf_rounded = round(max(0.0, min(1.0, float(cv_confidence))), 2)

    return TelemetryFrame(
        t_sec=point.t_sec,
        lat=point.lat,
        lon=point.lon,
        actual_speed_kmh=round(point.actual_speed_kmh, 1),
        posted_speed_kmh=round(point.posted_speed_kmh, 1),
        safe_speed_kmh=ev.safe_speed_kmh,
        curve_radius_m=None if point.curve_radius_m is None else round(point.curve_radius_m, 1),
        visibility_score=vis_int,
        condition=condition,
        cv_confidence=conf_rounded,
        fallback_active=ev.fallback_active,
        is_wet_or_low_vis=bool(point_wet),
        synthetic_gps_fallback=bool(point_synth),
        gps_source=point_gps_src,
        detections=list(detections),
        risk_level=ev.risk_level,
    )


def summarize_timeline(
    timeline: Sequence[TelemetryFrame],
    *,
    distance_km: float,
) -> TelemetrySummary:
    """Aggregate per-second TelemetryFrames into corridor-level summary metrics."""
    if not timeline:
        raise ValueError("Cannot summarize an empty telemetry timeline")

    count = len(timeline)
    avg_actual = sum(f.actual_speed_kmh for f in timeline) / count
    avg_safe = sum(f.safe_speed_kmh for f in timeline) / count
    critical_count = sum(1 for f in timeline if f.risk_level == "CRITICAL")
    caution_count = sum(1 for f in timeline if f.risk_level == "CAUTION")
    fallback_count = sum(1 for f in timeline if f.fallback_active)

    mean_pos_excess = (
        sum(max(0.0, f.actual_speed_kmh - f.safe_speed_kmh) for f in timeline) / count
    )
    critical_pct = (100.0 * critical_count) / count
    caution_pct = (100.0 * caution_count) / count

    raw_score = 100.0 - (0.70 * critical_pct) - (0.25 * caution_pct) - (0.80 * mean_pos_excess)
    safety_score = int(round(max(0.0, min(100.0, raw_score))))

    return TelemetrySummary(
        distance_km=round(max(0.0, float(distance_km)), 3),
        duration_sec=count,
        avg_actual_speed_kmh=round(avg_actual, 1),
        avg_safe_speed_kmh=round(avg_safe, 1),
        critical_seconds=critical_count,
        safety_score=safety_score,
        fallback_triggered_pct=round((100.0 * fallback_count) / count, 1),
    )


def evaluate_normalized_timeline(
    normalized: NormalizedGeoTimeline,
    cv_observations: Sequence[tuple[int | float, RoadCondition, float, Sequence[str]]],
) -> tuple[list[TelemetryFrame], TelemetrySummary]:
    """Integration helper combining NormalizedGeoTimeline with per-second CV tuples."""
    if len(normalized.points) != len(cv_observations):
        raise ValueError(
            f"Length mismatch: {len(normalized.points)} geo points vs {len(cv_observations)} CV observations"
        )

    frames = [
        evaluate_timeline_point(
            pt,
            visibility_score=vis,
            condition=cond,
            cv_confidence=conf,
            detections=dets,
            is_wet_or_low_vis=normalized.is_wet_or_low_vis,
            synthetic_gps_fallback=normalized.synthetic_gps_fallback,
            gps_source=normalized.gps_source,
        )
        for pt, (vis, cond, conf, dets) in zip(normalized.points, cv_observations)
    ]
    summary = summarize_timeline(frames, distance_km=normalized.distance_km)
    return frames, summary
