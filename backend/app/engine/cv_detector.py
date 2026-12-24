"""Road visibility, night-glare, rain/haze estimator & VRU/sign detector.

Pure OpenCV + Ultralytics YOLOv8n module (zero FastAPI/SQLite dependencies).
Phase 2 implements the deterministic OpenCV visibility/glare/rain estimator.
Phase 3 adds lazy-loaded YOLOv8n hazard detection, 2-3 FPS sampling, shoulder
proximity tagging, and junction/curve missing-sign occlusion checks.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Protocol, Sequence

import cv2
import numpy as np

from app.engine.contracts import GeoTimelinePoint, RoadCondition
from app.engine.safe_speed import CV_CONFIDENCE_FALLBACK_THRESHOLD

METRIC_TARGET_WIDTH = 480
GLARE_BRIGHTNESS_THRESHOLD = 235
ROI_TOP_FRAC = 0.35
ROI_BOTTOM_FRAC = 0.95
DARK_CHANNEL_KERNEL_SIZE = 7

DEFAULT_SAMPLE_FPS = 2.5
DEFAULT_YOLO_CONF = 0.25
SIGN_LOOKBACK_SEC = 2
CURVE_SIGN_CHECK_RADIUS_M = 250.0
SHOULDER_LEFT_FRAC = 0.32
SHOULDER_RIGHT_FRAC = 0.68

YOLO_CLASS_MAP: dict[str, str] = {
    "person": "pedestrian",
    "bicycle": "two_wheeler",
    "motorcycle": "two_wheeler",
    "motorbike": "two_wheeler",
    "cow": "cattle",
    "horse": "cattle",
    "sheep": "cattle",
    "dog": "cattle",
    "cat": "cattle",
    "bear": "cattle",
    "elephant": "cattle",
    "cattle": "cattle",
    "animal": "cattle",
    "bus": "heavy_vehicle",
    "truck": "heavy_vehicle",
    "stop sign": "traffic_sign",
    "traffic light": "traffic_sign",
    "speed_sign": "traffic_sign",
    "warning_sign": "traffic_sign",
    "traffic_sign": "traffic_sign",
    "sign": "traffic_sign",
}


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


@dataclass(frozen=True, slots=True)
class VisibilityMetrics:
    """OpenCV frame-level visibility, glare, haze, and confidence output."""

    visibility_score: int
    condition: RoadCondition
    cv_confidence: float
    mean_luminance: float
    contrast_std: float
    glare_bloom_ratio: float
    laplacian_var: float
    haze_score: float
    is_wet_or_low_vis: bool


@dataclass(frozen=True, slots=True)
class RawDetection:
    """Detector-agnostic bounding box returned by YOLO or a test mock."""

    class_name: str
    confidence: float
    bbox_xyxy: tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class DetectedBox:
    """Mapped road-hazard or traffic-sign detection box."""

    label: str
    raw_class: str
    confidence: float
    bbox_xyxy: tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class FrameCVAnalysis:
    """Combined OpenCV visibility + YOLO hazard/sign analysis for one frame or second."""

    visibility: VisibilityMetrics
    boxes: tuple[DetectedBox, ...] = field(default_factory=tuple)
    detections: tuple[str, ...] = field(default_factory=tuple)
    sign_detected: bool = False

    @property
    def visibility_score(self) -> int:
        return self.visibility.visibility_score

    @property
    def condition(self) -> RoadCondition:
        return self.visibility.condition

    @property
    def cv_confidence(self) -> float:
        return self.visibility.cv_confidence


class ObjectDetector(Protocol):
    """Protocol for pluggable object detectors (YOLOv8n or unit-test mocks)."""

    def detect(self, frame_bgr: np.ndarray) -> Sequence[RawDetection]:
        """Run object detection on a BGR frame."""


def _resize_for_metrics(frame_bgr: np.ndarray) -> np.ndarray:
    """Downscale large frames to keep per-frame OpenCV metrics sub-millisecond."""
    height, width = frame_bgr.shape[:2]
    if width <= METRIC_TARGET_WIDTH:
        return frame_bgr
    scale = METRIC_TARGET_WIDTH / float(width)
    target_h = max(1, int(round(height * scale)))
    return cv2.resize(frame_bgr, (METRIC_TARGET_WIDTH, target_h), interpolation=cv2.INTER_AREA)


def estimate_visibility(
    frame_bgr: np.ndarray,
    *,
    is_wet_or_low_vis: bool = False,
) -> VisibilityMetrics:
    """Compute visibility_score (0-100), condition, and cv_confidence (0-1).

    Computes 3 fast OpenCV metrics:
    1. Mean Luminance & Contrast (day vs. dusk/night)
    2. Headlight Glare Bloom Ratio (% saturated bright pixels in road ROI)
    3. Blur / Fog / Rain Haze Score (Laplacian variance + dark-channel proxy)
    """
    if frame_bgr is None or not isinstance(frame_bgr, np.ndarray) or frame_bgr.size == 0:
        raise ValueError("frame_bgr must be a non-empty numpy BGR image")
    if frame_bgr.ndim != 3 or frame_bgr.shape[2] < 3:
        raise ValueError(f"Expected 3-channel BGR image, got shape {frame_bgr.shape}")

    work = _resize_for_metrics(frame_bgr[:, :, :3])
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)

    mean_lum = float(np.mean(gray))
    contrast_std = float(np.std(gray))

    # 1. Road ROI headlight glare bloom ratio.
    h = gray.shape[0]
    y0 = int(round(h * ROI_TOP_FRAC))
    y1 = max(y0 + 1, int(round(h * ROI_BOTTOM_FRAC)))
    roi = gray[y0:y1, :]
    saturated_pixels = int(np.count_nonzero(roi >= GLARE_BRIGHTNESS_THRESHOLD))
    glare_bloom_ratio = saturated_pixels / float(roi.size)

    # 2. Sharpness via Laplacian variance + atmospheric veil via dark channel proxy.
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    min_channel = np.min(work, axis=2)
    kernel = np.ones((DARK_CHANNEL_KERNEL_SIZE, DARK_CHANNEL_KERNEL_SIZE), dtype=np.uint8)
    dark_channel = cv2.erode(min_channel, kernel)
    dark_channel_mean = float(np.mean(dark_channel)) / 255.0

    # Degenerate black / sensor-occluded frame fast path.
    if mean_lum < 12.0 and contrast_std < 3.0:
        return VisibilityMetrics(
            visibility_score=5 if not is_wet_or_low_vis else 3,
            condition="rain_low_vis" if is_wet_or_low_vis else "night_clear",
            cv_confidence=0.12,
            mean_luminance=round(mean_lum, 2),
            contrast_std=round(contrast_std, 2),
            glare_bloom_ratio=round(glare_bloom_ratio, 4),
            laplacian_var=round(laplacian_var, 2),
            haze_score=0.75,
            is_wet_or_low_vis=bool(is_wet_or_low_vis),
        )

    sharpness_score = min(1.0, laplacian_var / 140.0)
    contrast_score = min(1.0, contrast_std / 45.0)

    veil_component = _clamp((dark_channel_mean - 0.18) / 0.45, 0.0, 1.0)
    blur_component = 1.0 - sharpness_score
    low_contrast_component = 1.0 - contrast_score
    haze_score = _clamp(
        0.40 * blur_component + 0.35 * low_contrast_component + 0.25 * veil_component,
        0.0,
        1.0,
    )

    if mean_lum < 90.0:
        lum_score = _clamp(mean_lum / 90.0, 0.0, 1.0)
    elif mean_lum > 205.0:
        lum_score = _clamp(1.0 - (mean_lum - 205.0) / 80.0, 0.35, 1.0)
    else:
        lum_score = 1.0

    if mean_lum < 100.0:
        glare_penalty = _clamp(glare_bloom_ratio / 0.045, 0.0, 1.0)
    else:
        glare_penalty = _clamp(max(0.0, glare_bloom_ratio - 0.04) / 0.12, 0.0, 1.0)

    if mean_lum < 85.0:
        if glare_bloom_ratio >= 0.015:
            condition: RoadCondition = "night_glare"
        elif is_wet_or_low_vis or (haze_score >= 0.62 and contrast_std < 26.0):
            condition = "rain_low_vis"
        else:
            condition = "night_clear"
    else:
        if is_wet_or_low_vis:
            condition = "rain_low_vis"
        elif haze_score >= 0.55 and (laplacian_var < 60.0 or dark_channel_mean > 0.32):
            condition = "rain_low_vis"
        else:
            condition = "day"

    raw_vis = 100.0 * (
        0.35 * lum_score
        + 0.25 * contrast_score
        + 0.20 * sharpness_score
        + 0.20 * (1.0 - haze_score)
    )
    raw_vis *= 1.0 - 0.55 * glare_penalty
    if is_wet_or_low_vis:
        raw_vis = min(raw_vis * 0.80, 68.0)

    base_conf = (
        0.35 * _clamp(mean_lum / 75.0, 0.0, 1.0)
        + 0.35 * contrast_score
        + 0.30 * sharpness_score
    )
    raw_conf = base_conf * (1.0 - 0.65 * glare_penalty) * (1.0 - 0.48 * haze_score)
    if is_wet_or_low_vis:
        raw_conf *= 0.85

    return VisibilityMetrics(
        visibility_score=int(round(_clamp(raw_vis, 0.0, 100.0))),
        condition=condition,
        cv_confidence=round(_clamp(raw_conf, 0.05, 0.98), 2),
        mean_luminance=round(mean_lum, 2),
        contrast_std=round(contrast_std, 2),
        glare_bloom_ratio=round(glare_bloom_ratio, 4),
        laplacian_var=round(laplacian_var, 2),
        haze_score=round(haze_score, 3),
        is_wet_or_low_vis=bool(is_wet_or_low_vis),
    )


def resolve_default_yolo_weights() -> str:
    """Locate local cached YOLOv8n weights or fall back to standard model name."""
    env_path = os.getenv("VEGA_YOLO_MODEL")
    if env_path:
        return env_path

    candidates = (
        Path(__file__).resolve().parent / "weights" / "yolov8n.pt",
        Path.home() / ".cache" / "vega-audit" / "yolov8n.pt",
        Path("yolov8n.pt"),
    )
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return "yolov8n.pt"


class YOLOv8Detector:
    """Lazy-loaded Ultralytics YOLOv8n detector for road hazards and signs."""

    def __init__(
        self,
        model_path: str | Path | None = None,
        *,
        conf_threshold: float = DEFAULT_YOLO_CONF,
        device: str | None = None,
        allow_unavailable: bool = False,
    ) -> None:
        self.model_path = str(model_path) if model_path is not None else resolve_default_yolo_weights()
        self.conf_threshold = float(conf_threshold)
        self.device = device
        self.allow_unavailable = bool(allow_unavailable)
        self._model: Any = None
        self._load_failed = False

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        if self._load_failed:
            return None

        try:
            from ultralytics import YOLO

            self._model = YOLO(self.model_path)
            return self._model
        except Exception:
            if not self.allow_unavailable:
                raise
            self._load_failed = True
            return None

    def detect(self, frame_bgr: np.ndarray) -> list[RawDetection]:
        """Run YOLOv8n inference on a single BGR frame."""
        model = self._ensure_model()
        if model is None:
            return []

        predict_kwargs: dict[str, Any] = {
            "conf": self.conf_threshold,
            "verbose": False,
        }
        if self.device is not None:
            predict_kwargs["device"] = self.device

        results = model.predict(frame_bgr, **predict_kwargs)
        detections: list[RawDetection] = []
        for res in results:
            names = getattr(res, "names", {}) or {}
            boxes = getattr(res, "boxes", None)
            if boxes is None or len(boxes) == 0:
                continue

            xyxy_arr = boxes.xyxy.cpu().numpy()
            cls_arr = boxes.cls.cpu().numpy()
            conf_arr = boxes.conf.cpu().numpy()
            for coords, cls_id, conf in zip(xyxy_arr, cls_arr, conf_arr):
                raw_name = str(names.get(int(cls_id), str(int(cls_id)))).lower()
                x1, y1, x2, y2 = (int(round(v)) for v in coords[:4])
                detections.append(
                    RawDetection(
                        class_name=raw_name,
                        confidence=float(conf),
                        bbox_xyxy=(x1, y1, x2, y2),
                    )
                )
        return detections


def map_raw_detection(
    raw: RawDetection,
    frame_shape: tuple[int, ...],
) -> DetectedBox | None:
    """Map raw YOLO class + spatial coordinates into standardized engine hazard labels."""
    raw_name = raw.class_name.strip().lower()
    base_label = YOLO_CLASS_MAP.get(raw_name)
    if base_label is None:
        return None

    height, width = frame_shape[:2]
    x1, y1, x2, y2 = raw.bbox_xyxy
    x1_c = max(0, min(width - 1, x1))
    x2_c = max(x1_c + 1, min(width, x2))
    y1_c = max(0, min(height - 1, y1))
    y2_c = max(y1_c + 1, min(height, y2))

    label = base_label
    if base_label == "pedestrian" and width > 0:
        center_x_norm = ((x1_c + x2_c) * 0.5) / float(width)
        if center_x_norm <= SHOULDER_LEFT_FRAC or center_x_norm >= SHOULDER_RIGHT_FRAC:
            label = "pedestrian_shoulder"

    return DetectedBox(
        label=label,
        raw_class=raw_name,
        confidence=round(_clamp(raw.confidence, 0.0, 1.0), 3),
        bbox_xyxy=(x1_c, y1_c, x2_c, y2_c),
    )


def compute_sampling_step(fps: float, target_sample_fps: float = DEFAULT_SAMPLE_FPS) -> int:
    """Compute frame stride N so detector runs at ~2-3 FPS regardless of source FPS."""
    if fps <= 0.0 or target_sample_fps <= 0.0:
        return 1
    return max(1, int(round(fps / target_sample_fps)))


def needs_sign_warning(
    *,
    is_junction: bool,
    is_curve: bool,
    curve_radius_m: float | None,
    sign_detected_recently: bool,
) -> bool:
    """Flag approaching junctions or sharp curves where no traffic/speed sign was seen."""
    approaching_hazard = (
        is_junction
        or is_curve
        or (curve_radius_m is not None and curve_radius_m <= CURVE_SIGN_CHECK_RADIUS_M)
    )
    return approaching_hazard and not sign_detected_recently


def analyze_frame_cv(
    frame_bgr: np.ndarray,
    *,
    detector: ObjectDetector | Callable[[np.ndarray], Sequence[RawDetection]] | None = None,
    is_wet_or_low_vis: bool = False,
    is_junction: bool = False,
    is_curve: bool = False,
    curve_radius_m: float | None = None,
    sign_detected_recently: bool = False,
) -> FrameCVAnalysis:
    """Run visibility estimation + hazard detection + sign occlusion check on a frame."""
    visibility = estimate_visibility(frame_bgr, is_wet_or_low_vis=is_wet_or_low_vis)

    raw_items: Sequence[RawDetection]
    if detector is None:
        raw_items = ()
    elif callable(detector):
        raw_items = detector(frame_bgr)
    else:
        raw_items = detector.detect(frame_bgr)

    mapped_boxes: list[DetectedBox] = []
    ordered_tags: list[str] = []
    sign_seen_now = False

    for raw in raw_items:
        mapped = map_raw_detection(raw, frame_bgr.shape)
        if mapped is None:
            continue
        mapped_boxes.append(mapped)
        if mapped.label == "traffic_sign":
            sign_seen_now = True
        elif mapped.label not in ordered_tags:
            ordered_tags.append(mapped.label)

    if needs_sign_warning(
        is_junction=is_junction,
        is_curve=is_curve,
        curve_radius_m=curve_radius_m,
        sign_detected_recently=sign_seen_now or sign_detected_recently,
    ):
        ordered_tags.append("no_sign_warning")

    return FrameCVAnalysis(
        visibility=visibility,
        boxes=tuple(mapped_boxes),
        detections=tuple(ordered_tags),
        sign_detected=sign_seen_now,
    )


def aggregate_second_cv(
    analyses: Sequence[FrameCVAnalysis],
    point: GeoTimelinePoint,
    *,
    recent_sign_history: Iterable[bool] = (),
) -> FrameCVAnalysis:
    """Aggregate multiple sampled frames within one second into a single FrameCVAnalysis."""
    if not analyses:
        raise ValueError("analyses must contain at least one FrameCVAnalysis")

    # Conservative visibility/confidence: take the lowest cv_confidence frame in the second.
    worst_vis_idx = min(
        range(len(analyses)),
        key=lambda i: (analyses[i].cv_confidence, analyses[i].visibility_score),
    )
    rep_vis = analyses[worst_vis_idx].visibility

    # Keep boxes from the frame with the richest hazard detections (tie-break by worst vis).
    best_box_idx = max(
        range(len(analyses)),
        key=lambda i: (len(analyses[i].boxes), -analyses[i].cv_confidence),
    )
    rep_boxes = analyses[best_box_idx].boxes

    merged_tags: list[str] = []
    sign_seen_now = any(a.sign_detected for a in analyses)
    for analysis in analyses:
        for tag in analysis.detections:
            if tag == "no_sign_warning":
                continue
            if tag not in merged_tags:
                merged_tags.append(tag)

    sign_recent = sign_seen_now or any(recent_sign_history)
    if needs_sign_warning(
        is_junction=point.is_junction,
        is_curve=point.is_curve,
        curve_radius_m=point.curve_radius_m,
        sign_detected_recently=sign_recent,
    ):
        merged_tags.append("no_sign_warning")

    return FrameCVAnalysis(
        visibility=rep_vis,
        boxes=rep_boxes,
        detections=tuple(merged_tags),
        sign_detected=sign_seen_now,
    )


def is_fallback_confidence(cv_confidence: float) -> bool:
    """Check whether CV confidence triggers conservative geometry fallback."""
    return cv_confidence < CV_CONFIDENCE_FALLBACK_THRESHOLD
