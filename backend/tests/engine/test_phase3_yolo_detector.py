"""Phase 3 unit & integration tests for YOLOv8n hazard detection & occlusion checks."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.engine import (
    GeoTimelinePoint,
    RawDetection,
    YOLOv8Detector,
    aggregate_second_cv,
    analyze_frame_cv,
    compute_sampling_step,
    evaluate_timeline_point,
    map_raw_detection,
    needs_sign_warning,
)
from tests.engine.conftest import make_synthetic_frame


class MockDetector:
    """Deterministic mock detector returning pre-configured RawDetections."""

    def __init__(self, items: list[RawDetection]) -> None:
        self._items = items

    def detect(self, frame_bgr: np.ndarray) -> list[RawDetection]:
        return list(self._items)


def test_map_raw_detection_shoulder_vs_center_and_classes() -> None:
    shape = (360, 640, 3)

    # Person on left shoulder (x center = 60 / 640 = 0.09)
    shoulder_person = map_raw_detection(
        RawDetection("person", 0.88, (30, 180, 90, 330)),
        shape,
    )
    assert shoulder_person is not None
    assert shoulder_person.label == "pedestrian_shoulder"

    # Person in center lane (x center = 320 / 640 = 0.50)
    center_person = map_raw_detection(
        RawDetection("person", 0.91, (295, 180, 345, 330)),
        shape,
    )
    assert center_person is not None
    assert center_person.label == "pedestrian"

    # Cattle, two-wheeler, heavy vehicle, sign, and ignored class (e.g. potted plant)
    assert map_raw_detection(RawDetection("cow", 0.77, (100, 200, 200, 300)), shape).label == "cattle"  # type: ignore[union-attr]
    assert map_raw_detection(RawDetection("motorcycle", 0.82, (200, 200, 260, 300)), shape).label == "two_wheeler"  # type: ignore[union-attr]
    assert map_raw_detection(RawDetection("truck", 0.85, (300, 140, 460, 310)), shape).label == "heavy_vehicle"  # type: ignore[union-attr]
    assert map_raw_detection(RawDetection("stop sign", 0.90, (500, 80, 560, 140)), shape).label == "traffic_sign"  # type: ignore[union-attr]
    assert map_raw_detection(RawDetection("potted plant", 0.95, (10, 10, 40, 40)), shape) is None


def test_needs_sign_warning_triggers_on_unmarked_curve_or_junction() -> None:
    assert needs_sign_warning(
        is_junction=True, is_curve=False, curve_radius_m=None, sign_detected_recently=False
    ) is True
    assert needs_sign_warning(
        is_junction=False, is_curve=True, curve_radius_m=140.0, sign_detected_recently=False
    ) is True
    assert needs_sign_warning(
        is_junction=True, is_curve=True, curve_radius_m=115.0, sign_detected_recently=True
    ) is False
    assert needs_sign_warning(
        is_junction=False, is_curve=False, curve_radius_m=600.0, sign_detected_recently=False
    ) is False


def test_analyze_frame_cv_combines_hazards_and_sign_occlusion() -> None:
    frame = make_synthetic_frame()
    mock = MockDetector(
        [
            RawDetection("person", 0.89, (25, 190, 80, 330)),
            RawDetection("cow", 0.74, (450, 210, 570, 320)),
        ]
    )
    res = analyze_frame_cv(
        frame,
        detector=mock,
        is_junction=True,
        is_curve=True,
        curve_radius_m=120.0,
    )
    assert res.detections == ("pedestrian_shoulder", "cattle", "no_sign_warning")
    assert res.sign_detected is False
    assert len(res.boxes) == 2

    # When a traffic sign is detected, no_sign_warning must NOT be emitted.
    mock_with_sign = MockDetector(
        [
            RawDetection("person", 0.89, (25, 190, 80, 330)),
            RawDetection("stop sign", 0.92, (500, 90, 550, 140)),
        ]
    )
    res_signed = analyze_frame_cv(
        frame,
        detector=mock_with_sign,
        is_junction=True,
        is_curve=True,
        curve_radius_m=120.0,
    )
    assert res_signed.sign_detected is True
    assert res_signed.detections == ("pedestrian_shoulder",)


def test_compute_sampling_step_targets_2_to_3_fps() -> None:
    assert compute_sampling_step(30.0, 2.5) == 12
    assert compute_sampling_step(25.0, 2.5) == 10
    assert compute_sampling_step(2.0, 2.5) == 1


def test_aggregate_second_cv_and_evaluate_timeline_point() -> None:
    frame = make_synthetic_frame()
    pt = GeoTimelinePoint.from_mapping(
        {
            "t_sec": 1,
            "lat": 20.2962,
            "lon": 85.8246,
            "actual_speed_kmh": 70.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 115.0,
            "is_junction": True,
            "is_curve": True,
        }
    )
    f1 = analyze_frame_cv(
        frame,
        detector=MockDetector([RawDetection("person", 0.90, (20, 180, 80, 320))]),
        is_junction=pt.is_junction,
        is_curve=pt.is_curve,
        curve_radius_m=pt.curve_radius_m,
    )
    f2 = analyze_frame_cv(
        frame,
        detector=MockDetector([RawDetection("motorcycle", 0.85, (280, 200, 340, 310))]),
        is_junction=pt.is_junction,
        is_curve=pt.is_curve,
        curve_radius_m=pt.curve_radius_m,
    )
    agg = aggregate_second_cv([f1, f2], pt)
    assert set(agg.detections) == {"pedestrian_shoulder", "two_wheeler", "no_sign_warning"}

    telemetry = evaluate_timeline_point(
        pt,
        visibility_score=agg.visibility_score,
        condition=agg.condition,
        cv_confidence=agg.cv_confidence,
        detections=agg.detections,
    )
    assert telemetry.risk_level == "CRITICAL"
    assert "no_sign_warning" in telemetry.detections


def test_yolo_detector_allow_unavailable_graceful_fallback(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.pt"
    det = YOLOv8Detector(model_path=missing, allow_unavailable=True)
    assert det.detect(make_synthetic_frame()) == []


def test_integration_real_yolov8n_inference() -> None:
    """Integration test: load real YOLOv8n weights if cached, otherwise verify error or run."""
    weights = Path.home() / ".cache" / "vega-audit" / "yolov8n.pt"
    if not weights.is_file():
        pytest.skip(f"Real yolov8n.pt not cached at {weights}; run weight fetch to enable")

    det = YOLOv8Detector(model_path=weights, conf_threshold=0.25, allow_unavailable=False)
    frame = make_synthetic_frame(width=640, height=480)
    # Draw a bright synthetic scene and verify real Ultralytics model executes cleanly.
    detections = det.detect(frame)
    assert isinstance(detections, list)
