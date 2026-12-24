"""Phase 1 unit and integration tests for safe_speed.py."""

from __future__ import annotations

import math

import pytest

from app.engine import (
    CV_CONFIDENCE_FALLBACK_THRESHOLD,
    classify_risk_level,
    compute_curve_safe_speed_kmh,
    compute_hazard_multiplier,
    compute_sight_distance_safe_speed_kmh,
    evaluate_normalized_timeline,
    evaluate_safe_speed,
    normalize_geo_timeline,
    summarize_timeline,
    visibility_score_to_ssd_m,
)


def test_irc_curve_safe_speed_dry_and_wet_exact_math() -> None:
    radius = 120.0
    dry = compute_curve_safe_speed_kmh(radius, is_wet=False)
    wet = compute_curve_safe_speed_kmh(radius, is_wet=True)
    assert dry is not None and wet is not None

    expected_dry = 3.6 * math.sqrt(9.81 * 120.0 * (0.07 + 0.15))
    expected_wet = 3.6 * math.sqrt(9.81 * 120.0 * (0.07 + 0.10))
    assert math.isclose(dry, expected_dry, rel_tol=1e-9)
    assert math.isclose(wet, expected_wet, rel_tol=1e-9)
    assert wet < dry


@pytest.mark.parametrize("bad_radius", [None, 0.0, -45.0, float("nan"), float("inf")])
def test_irc_curve_handles_degenerate_radius(bad_radius: float | None) -> None:
    assert compute_curve_safe_speed_kmh(bad_radius) is None


def test_sight_distance_solver_roundtrip_exact() -> None:
    for score, is_wet, mu in [(100, False, 0.35), (50, False, 0.35), (38, True, 0.25), (0, True, 0.25)]:
        d_target = visibility_score_to_ssd_m(score)
        v_kmh = compute_sight_distance_safe_speed_kmh(score, is_wet=is_wet)
        v_mps = v_kmh / 3.6
        d_recomputed = v_mps * 2.5 + (v_mps ** 2) / (2.0 * 9.81 * mu)
        assert math.isclose(d_recomputed, d_target, rel_tol=1e-6)


def test_wet_sight_distance_is_stricter_than_dry() -> None:
    dry = compute_sight_distance_safe_speed_kmh(60, is_wet=False)
    wet = compute_sight_distance_safe_speed_kmh(60, is_wet=True)
    assert wet < dry


def test_hazard_multiplier_deduplicates_same_category_and_floors() -> None:
    single = compute_hazard_multiplier(["pedestrian"])
    dup = compute_hazard_multiplier(["pedestrian", "pedestrian_shoulder"])
    assert math.isclose(single, 0.75)
    assert math.isclose(dup, 0.75)

    extreme = compute_hazard_multiplier(
        ["pedestrian_shoulder", "cattle", "two_wheeler", "heavy_vehicle", "no_sign_warning"]
    )
    assert extreme == 0.50


def test_fallback_threshold_boundary() -> None:
    below = evaluate_safe_speed(
        actual_speed_kmh=65.0,
        posted_speed_kmh=60.0,
        curve_radius_m=115.0,
        visibility_score=70,
        condition="night_glare",
        cv_confidence=CV_CONFIDENCE_FALLBACK_THRESHOLD - 0.01,
    )
    at_boundary = evaluate_safe_speed(
        actual_speed_kmh=65.0,
        posted_speed_kmh=60.0,
        curve_radius_m=115.0,
        visibility_score=70,
        condition="night_glare",
        cv_confidence=CV_CONFIDENCE_FALLBACK_THRESHOLD,
    )
    assert below.fallback_active is True
    assert at_boundary.fallback_active is False
    assert below.safe_speed_kmh < at_boundary.safe_speed_kmh


def test_is_wet_or_low_vis_flag_reduces_safe_speed_even_in_day_condition() -> None:
    dry = evaluate_safe_speed(
        actual_speed_kmh=60.0,
        posted_speed_kmh=60.0,
        curve_radius_m=150.0,
        visibility_score=80,
        condition="day",
        cv_confidence=0.90,
        is_wet_or_low_vis=False,
    )
    wet = evaluate_safe_speed(
        actual_speed_kmh=60.0,
        posted_speed_kmh=60.0,
        curve_radius_m=150.0,
        visibility_score=80,
        condition="day",
        cv_confidence=0.90,
        is_wet_or_low_vis=True,
    )
    assert wet.is_wet_effective is True
    assert dry.is_wet_effective is False
    assert wet.safe_speed_kmh < dry.safe_speed_kmh


def test_safe_speed_respects_posted_cap_and_minimum_floor() -> None:
    capped = evaluate_safe_speed(
        actual_speed_kmh=55.0,
        posted_speed_kmh=50.0,
        curve_radius_m=None,
        visibility_score=100,
        condition="day",
        cv_confidence=0.95,
    )
    assert capped.safe_speed_kmh == 50.0

    floored = evaluate_safe_speed(
        actual_speed_kmh=40.0,
        posted_speed_kmh=40.0,
        curve_radius_m=5.0,
        visibility_score=0,
        condition="rain_low_vis",
        cv_confidence=0.20,
        detections=["cattle", "pedestrian_shoulder", "no_sign_warning"],
        is_wet_or_low_vis=True,
    )
    assert floored.safe_speed_kmh == 15.0


def test_classify_risk_level_boundaries() -> None:
    assert classify_risk_level(40.0, 40.0) == "SAFE"
    assert classify_risk_level(45.0, 40.0) == "CAUTION"
    assert classify_risk_level(50.0, 40.0) == "CAUTION"
    assert classify_risk_level(50.1, 40.0) == "CRITICAL"


def test_integration_normalized_timeline_to_telemetry_and_summary(sample_geo_points: list[dict]) -> None:
    norm = normalize_geo_timeline(
        {
            "synthetic_gps_fallback": True,
            "is_wet_or_low_vis": True,
            "timeline": sample_geo_points,
        }
    )
    cv_obs = [
        (85, "day", 0.91, []),
        (55, "rain_low_vis", 0.52, ["no_sign_warning"]),
        (35, "rain_low_vis", 0.39, ["pedestrian_shoulder", "no_sign_warning"]),
        (75, "rain_low_vis", 0.72, []),
    ]
    frames, summary = evaluate_normalized_timeline(norm, cv_obs)

    assert len(frames) == 4
    assert all(f.synthetic_gps_fallback is True for f in frames)
    assert all(f.gps_source == "interpolated" for f in frames)
    assert all(f.is_wet_or_low_vis is True for f in frames)
    assert frames[2].fallback_active is True
    assert frames[2].risk_level == "CRITICAL"

    assert summary.duration_sec == 4
    assert summary.critical_seconds >= 1
    assert summary.fallback_triggered_pct == 25.0
    assert 0 <= summary.safety_score <= 100


def test_summarize_timeline_rejects_empty() -> None:
    with pytest.raises(ValueError):
        summarize_timeline([], distance_km=1.0)
