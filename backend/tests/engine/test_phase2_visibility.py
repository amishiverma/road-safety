"""Phase 2 unit & integration tests for OpenCV visibility, glare, and rain estimator."""

from __future__ import annotations

import cv2
import numpy as np
import pytest

from app.engine import (
    CV_CONFIDENCE_FALLBACK_THRESHOLD,
    estimate_visibility,
    evaluate_safe_speed,
)


def _make_day_frame(width: int = 640, height: int = 360) -> np.ndarray:
    frame = np.full((height, width, 3), (185, 165, 140), dtype=np.uint8)
    # Dark textured asphalt & crisp road markings + roadside tree/sign contrast.
    cv2.rectangle(frame, (0, height // 2), (width, height), (55, 58, 60), -1)
    cv2.line(frame, (width // 2 - 140, height), (width // 2 - 25, height // 2 + 12), (225, 225, 225), 5)
    cv2.line(frame, (width // 2 + 140, height), (width // 2 + 25, height // 2 + 12), (225, 225, 225), 5)
    cv2.rectangle(frame, (470, 95), (535, 165), (30, 40, 210), -1)
    cv2.rectangle(frame, (482, 108), (523, 152), (240, 240, 240), 3)
    return frame


def _make_night_clear_frame(width: int = 640, height: int = 360) -> np.ndarray:
    frame = np.full((height, width, 3), (18, 18, 22), dtype=np.uint8)
    cv2.rectangle(frame, (0, height // 2), (width, height), (28, 30, 34), -1)
    # Crisp headlight-illuminated lane markings, no saturated glare bloom.
    cv2.line(frame, (width // 2 - 130, height), (width // 2 - 22, height // 2 + 15), (185, 185, 185), 4)
    cv2.line(frame, (width // 2 + 130, height), (width // 2 + 22, height // 2 + 15), (185, 185, 185), 4)
    cv2.rectangle(frame, (80, 120), (160, 175), (70, 75, 85), 3)
    return frame


def _make_night_glare_frame(width: int = 640, height: int = 360) -> np.ndarray:
    frame = np.full((height, width, 3), (12, 12, 16), dtype=np.uint8)
    cv2.rectangle(frame, (0, height // 2), (width, height), (20, 20, 24), -1)
    # Strong oncoming headlight bloom inside road ROI.
    cv2.circle(frame, (250, 205), 46, (255, 255, 255), -1)
    cv2.circle(frame, (375, 205), 46, (255, 255, 255), -1)
    frame = cv2.GaussianBlur(frame, (21, 21), 8)
    return frame


def _make_rain_haze_frame(width: int = 640, height: int = 360) -> np.ndarray:
    base = _make_day_frame(width=width, height=height)
    # Heavy atmospheric veil + blur simulating monsoon spray/fog.
    veil = np.full_like(base, (185, 185, 185))
    hazy = cv2.addWeighted(base, 0.25, veil, 0.75, 0.0)
    return cv2.GaussianBlur(hazy, (19, 19), 6)


def test_day_frame_visibility_and_confidence() -> None:
    metrics = estimate_visibility(_make_day_frame(), is_wet_or_low_vis=False)
    assert metrics.condition == "day"
    assert metrics.visibility_score >= 70
    assert metrics.cv_confidence >= 0.65
    assert metrics.glare_bloom_ratio < 0.02


def test_night_clear_frame_classification() -> None:
    metrics = estimate_visibility(_make_night_clear_frame(), is_wet_or_low_vis=False)
    assert metrics.condition == "night_clear"
    assert 20 <= metrics.visibility_score <= 70
    assert metrics.glare_bloom_ratio < 0.015


def test_night_glare_frame_triggers_low_confidence_fallback() -> None:
    metrics = estimate_visibility(_make_night_glare_frame(), is_wet_or_low_vis=False)
    assert metrics.condition == "night_glare"
    assert metrics.glare_bloom_ratio >= 0.015
    assert metrics.cv_confidence < CV_CONFIDENCE_FALLBACK_THRESHOLD
    assert metrics.visibility_score < 50


def test_rain_haze_frame_classification_and_degradation() -> None:
    day = estimate_visibility(_make_day_frame(), is_wet_or_low_vis=False)
    rain = estimate_visibility(_make_rain_haze_frame(), is_wet_or_low_vis=True)
    assert rain.condition == "rain_low_vis"
    assert rain.visibility_score < day.visibility_score
    assert rain.cv_confidence < day.cv_confidence
    assert rain.cv_confidence < CV_CONFIDENCE_FALLBACK_THRESHOLD


def test_is_wet_or_low_vis_flag_fuses_with_day_frame() -> None:
    dry = estimate_visibility(_make_day_frame(), is_wet_or_low_vis=False)
    wet = estimate_visibility(_make_day_frame(), is_wet_or_low_vis=True)
    assert wet.condition == "rain_low_vis"
    assert wet.is_wet_or_low_vis is True
    assert wet.visibility_score < dry.visibility_score
    assert wet.cv_confidence < dry.cv_confidence


def test_black_occluded_frame_stays_bounded_and_triggers_fallback() -> None:
    black = np.zeros((360, 640, 3), dtype=np.uint8)
    metrics = estimate_visibility(black, is_wet_or_low_vis=False)
    assert 0 <= metrics.visibility_score <= 10
    assert metrics.cv_confidence < CV_CONFIDENCE_FALLBACK_THRESHOLD


@pytest.mark.parametrize(
    "bad_frame",
    [
        None,
        np.array([], dtype=np.uint8),
        np.zeros((100, 100), dtype=np.uint8),
    ],
)
def test_estimate_visibility_rejects_invalid_frames(bad_frame: object) -> None:
    with pytest.raises(ValueError):
        estimate_visibility(bad_frame)  # type: ignore[arg-type]


def test_integration_visibility_feeds_safe_speed_fallback() -> None:
    glare = estimate_visibility(_make_night_glare_frame(), is_wet_or_low_vis=False)
    ev = evaluate_safe_speed(
        actual_speed_kmh=68.0,
        posted_speed_kmh=60.0,
        curve_radius_m=115.0,
        visibility_score=glare.visibility_score,
        condition=glare.condition,
        cv_confidence=glare.cv_confidence,
        is_wet_or_low_vis=glare.is_wet_or_low_vis,
    )
    assert ev.fallback_active is True
    assert ev.safe_speed_kmh < 45.0
    assert ev.risk_level == "CRITICAL"
