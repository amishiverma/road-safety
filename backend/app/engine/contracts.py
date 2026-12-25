"""Pure-Python contracts and input/output normalizers for the Vega-Audit engine.

Strictly isolated from FastAPI, SQLite, and web routing layers.
Honors the 4 frozen team-sync fields:
- gps_source ("real" | "interpolated")
- synthetic_gps_fallback (bool)
- snapshot_url (str)
- is_wet_or_low_vis (bool)
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Iterable, Literal, Mapping, Sequence

GpsSource = Literal["real", "interpolated"]
RoadCondition = Literal["day", "night_clear", "night_glare", "rain_low_vis"]
RiskLevel = Literal["SAFE", "CAUTION", "CRITICAL"]

VALID_GPS_SOURCES: tuple[str, ...] = ("real", "interpolated")
VALID_ROAD_CONDITIONS: tuple[str, ...] = (
    "day",
    "night_clear",
    "night_glare",
    "rain_low_vis",
)
VALID_RISK_LEVELS: tuple[str, ...] = ("SAFE", "CAUTION", "CRITICAL")

DEFAULT_STATIC_OUTPUT_PREFIX = "/static/outputs"
DEFAULT_POSTED_SPEED_KMH = 60.0


def _ensure_finite(value: Any, name: str) -> float:
    """Convert numeric input to float and reject NaN/Inf."""
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric, got {value!r}") from exc
    if not math.isfinite(num):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return num


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers between two WGS84 coordinates."""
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


def compute_polyline_distance_km(points: Sequence[GeoTimelinePoint]) -> float:
    """Sum Haversine segment lengths across ordered timeline points."""
    if len(points) < 2:
        return 0.0
    total = 0.0
    for prev, curr in zip(points, points[1:]):
        total += _haversine_km(prev.lat, prev.lon, curr.lat, curr.lon)
    return round(total, 3)


def format_output_url(filename: str, static_prefix: str = DEFAULT_STATIC_OUTPUT_PREFIX) -> str:
    """Build URL path under FastAPI StaticFiles mount for storage/outputs/."""
    clean_name = filename.lstrip("/\\")
    clean_prefix = static_prefix.rstrip("/")
    return f"{clean_prefix}/{clean_name}"


@dataclass(frozen=True, slots=True)
class GeoTimelinePoint:
    """Single 1-Hz geospatial & road-geometry record consumed by the engine."""

    t_sec: int
    lat: float
    lon: float
    actual_speed_kmh: float
    posted_speed_kmh: float = DEFAULT_POSTED_SPEED_KMH
    curve_radius_m: float | None = None
    is_junction: bool = False
    is_curve: bool = False
    is_wet_or_low_vis: bool | None = None
    synthetic_gps_fallback: bool | None = None
    gps_source: GpsSource | None = None

    @classmethod
    def from_mapping(cls, raw: Mapping[str, Any]) -> GeoTimelinePoint:
        """Parse and validate a dict-like timeline point."""
        for required_key in ("t_sec", "lat", "lon", "actual_speed_kmh"):
            if required_key not in raw:
                raise ValueError(f"Missing required geo_timeline field: {required_key!r}")

        t_sec_float = _ensure_finite(raw["t_sec"], "t_sec")
        if t_sec_float < 0:
            raise ValueError(f"t_sec must be >= 0, got {t_sec_float}")

        lat = _ensure_finite(raw["lat"], "lat")
        lon = _ensure_finite(raw["lon"], "lon")
        if not (-90.0 <= lat <= 90.0):
            raise ValueError(f"lat out of [-90, 90]: {lat}")
        if not (-180.0 <= lon <= 180.0):
            raise ValueError(f"lon out of [-180, 180]: {lon}")

        actual_speed = max(0.0, _ensure_finite(raw["actual_speed_kmh"], "actual_speed_kmh"))

        posted_raw = raw.get("posted_speed_kmh", DEFAULT_POSTED_SPEED_KMH)
        posted_speed = (
            DEFAULT_POSTED_SPEED_KMH
            if posted_raw is None
            else max(5.0, _ensure_finite(posted_raw, "posted_speed_kmh"))
        )

        radius_raw = raw.get("curve_radius_m")
        curve_radius: float | None
        if radius_raw is None:
            curve_radius = None
        else:
            r_val = float(radius_raw)
            if math.isnan(r_val):
                raise ValueError("curve_radius_m cannot be NaN")
            curve_radius = r_val if math.isfinite(r_val) and r_val > 0 else None

        gps_src = raw.get("gps_source")
        if gps_src is not None and gps_src not in VALID_GPS_SOURCES:
            raise ValueError(f"Invalid gps_source: {gps_src!r}")

        is_wet = raw.get("is_wet_or_low_vis")
        synth = raw.get("synthetic_gps_fallback")

        return cls(
            t_sec=int(round(t_sec_float)),
            lat=lat,
            lon=lon,
            actual_speed_kmh=actual_speed,
            posted_speed_kmh=posted_speed,
            curve_radius_m=curve_radius,
            is_junction=bool(raw.get("is_junction", False)),
            is_curve=bool(raw.get("is_curve", False))
            or (curve_radius is not None and curve_radius <= 300.0),
            is_wet_or_low_vis=None if is_wet is None else bool(is_wet),
            synthetic_gps_fallback=None if synth is None else bool(synth),
            gps_source=gps_src,
        )


@dataclass(frozen=True, slots=True)
class NormalizedGeoTimeline:
    """Normalized geo_timeline ready for CV, physics, and telemetry assembly."""

    points: tuple[GeoTimelinePoint, ...]
    synthetic_gps_fallback: bool
    gps_source: GpsSource
    is_wet_or_low_vis: bool
    distance_km: float


def normalize_geo_timeline(
    geo_timeline: Sequence[Mapping[str, Any] | GeoTimelinePoint] | Mapping[str, Any],
    *,
    is_wet_or_low_vis: bool | None = None,
    synthetic_gps_fallback: bool | None = None,
    gps_source: GpsSource | None = None,
) -> NormalizedGeoTimeline:
    """Normalize either a raw point list or a wrapper dict into NormalizedGeoTimeline.

    Precedence for locked flags:
    explicit function kwargs > wrapper dict fields > per-point hints > safe defaults.
    """
    wrapper: Mapping[str, Any] = {}
    raw_points: Iterable[Mapping[str, Any] | GeoTimelinePoint]

    if isinstance(geo_timeline, Mapping):
        wrapper = geo_timeline
        if "timeline" in geo_timeline:
            raw_points = geo_timeline["timeline"]
        elif "points" in geo_timeline:
            raw_points = geo_timeline["points"]
        else:
            raise ValueError("Wrapper geo_timeline dict must contain 'timeline' or 'points'")
    else:
        raw_points = geo_timeline

    parsed: list[GeoTimelinePoint] = []
    for item in raw_points:
        if isinstance(item, GeoTimelinePoint):
            parsed.append(item)
        elif isinstance(item, Mapping):
            parsed.append(GeoTimelinePoint.from_mapping(item))
        else:
            raise ValueError(f"Unsupported geo_timeline element type: {type(item).__name__}")

    if not parsed:
        raise ValueError("geo_timeline must contain at least one point")

    parsed.sort(key=lambda pt: pt.t_sec)

    # Resolve locked boolean/source flags across kwargs, wrapper, and points.
    point_synth = next(
        (pt.synthetic_gps_fallback for pt in parsed if pt.synthetic_gps_fallback is not None),
        None,
    )
    point_gps_src = next(
        (pt.gps_source for pt in parsed if pt.gps_source is not None),
        None,
    )
    point_wet = any(bool(pt.is_wet_or_low_vis) for pt in parsed)

    resolved_synth = (
        synthetic_gps_fallback
        if synthetic_gps_fallback is not None
        else wrapper.get("synthetic_gps_fallback", point_synth)
    )
    resolved_gps_src = (
        gps_source
        if gps_source is not None
        else wrapper.get("gps_source", point_gps_src)
    )

    if resolved_gps_src is not None and resolved_gps_src not in VALID_GPS_SOURCES:
        raise ValueError(f"Invalid gps_source: {resolved_gps_src!r}")

    if resolved_synth is None and resolved_gps_src is None:
        final_synth = False
        final_gps_src: GpsSource = "real"
    elif resolved_synth is None:
        final_gps_src = resolved_gps_src  # type: ignore[assignment]
        final_synth = final_gps_src == "interpolated"
    elif resolved_gps_src is None:
        final_synth = bool(resolved_synth)
        final_gps_src = "interpolated" if final_synth else "real"
    else:
        final_synth = bool(resolved_synth)
        final_gps_src = resolved_gps_src  # type: ignore[assignment]

    if is_wet_or_low_vis is not None:
        final_wet = bool(is_wet_or_low_vis)
    elif "is_wet_or_low_vis" in wrapper and wrapper["is_wet_or_low_vis"] is not None:
        final_wet = bool(wrapper["is_wet_or_low_vis"])
    else:
        final_wet = point_wet

    wrapper_dist = wrapper.get("distance_km")
    if wrapper_dist is not None:
        distance_km = max(0.0, round(_ensure_finite(wrapper_dist, "distance_km"), 3))
    else:
        distance_km = compute_polyline_distance_km(parsed)

    # Propagate resolved flags consistently onto normalized points if missing.
    normalized_points = tuple(
        GeoTimelinePoint(
            t_sec=pt.t_sec,
            lat=pt.lat,
            lon=pt.lon,
            actual_speed_kmh=pt.actual_speed_kmh,
            posted_speed_kmh=pt.posted_speed_kmh,
            curve_radius_m=pt.curve_radius_m,
            is_junction=pt.is_junction,
            is_curve=pt.is_curve,
            is_wet_or_low_vis=(
                final_wet if pt.is_wet_or_low_vis is None else pt.is_wet_or_low_vis
            ),
            synthetic_gps_fallback=(
                final_synth
                if pt.synthetic_gps_fallback is None
                else pt.synthetic_gps_fallback
            ),
            gps_source=final_gps_src if pt.gps_source is None else pt.gps_source,
        )
        for pt in parsed
    )

    return NormalizedGeoTimeline(
        points=normalized_points,
        synthetic_gps_fallback=final_synth,
        gps_source=final_gps_src,
        is_wet_or_low_vis=final_wet,
        distance_km=distance_km,
    )


@dataclass(slots=True)
class TelemetryFrame:
    """Per-second telemetry record matching GET /api/v1/audits/{job_id}/telemetry."""

    t_sec: int
    lat: float
    lon: float
    actual_speed_kmh: float
    posted_speed_kmh: float
    safe_speed_kmh: float
    curve_radius_m: float | None
    visibility_score: int
    condition: RoadCondition
    cv_confidence: float
    fallback_active: bool
    is_wet_or_low_vis: bool
    synthetic_gps_fallback: bool
    gps_source: GpsSource
    detections: list[str] = field(default_factory=list)
    risk_level: RiskLevel = "SAFE"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return asdict(self)


@dataclass(slots=True)
class TelemetrySummary:
    """Corridor-level summary metrics for telemetry response."""

    distance_km: float
    duration_sec: int
    avg_actual_speed_kmh: float
    avg_safe_speed_kmh: float
    critical_seconds: int
    safety_score: int
    fallback_triggered_pct: float

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return asdict(self)


@dataclass(slots=True)
class SnapshotRecord:
    """Saved blackspot/critical frame JPEG metadata in storage/outputs/."""

    blackspot_id: str
    t_sec: int
    lat: float
    lon: float
    snapshot_path: str
    snapshot_url: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict."""
        return asdict(self)


@dataclass(slots=True)
class AuditEngineResult:
    """Top-level output returned by analyze_video()."""

    job_id: str
    video_path: str
    video_url: str
    gps_source: GpsSource
    synthetic_gps_fallback: bool
    is_wet_or_low_vis: bool
    summary: TelemetrySummary
    timeline: list[TelemetryFrame]
    snapshots: list[SnapshotRecord] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict matching the API contract."""
        return {
            "job_id": self.job_id,
            "video_path": self.video_path,
            "video_url": self.video_url,
            "gps_source": self.gps_source,
            "synthetic_gps_fallback": self.synthetic_gps_fallback,
            "is_wet_or_low_vis": self.is_wet_or_low_vis,
            "summary": self.summary.to_dict(),
            "timeline": [frame.to_dict() for frame in self.timeline],
            "snapshots": [snap.to_dict() for snap in self.snapshots],
        }


@dataclass(frozen=True, slots=True)
class BenchmarkRow:
    """Model honesty benchmark row for GET /api/v1/benchmarks."""

    condition: RoadCondition | Literal["day_rural"]
    sample_clips: int
    sign_recall: float
    vru_precision: float
    avg_cv_confidence: float
    avg_visibility_score: int
    fallback_rate_pct: float
    failure_modes: list[str]

    @property
    def sign_recall_pct(self) -> float:
        return round(self.sign_recall * 100.0, 1)

    @property
    def vru_precision_pct(self) -> float:
        return round(self.vru_precision * 100.0, 1)

    @property
    def failure_mode(self) -> str:
        return "; ".join(self.failure_modes) if self.failure_modes else ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize to JSON-compatible dict including frontend pct aliases."""
        data = asdict(self)
        data["sign_recall_pct"] = self.sign_recall_pct
        data["vru_precision_pct"] = self.vru_precision_pct
        data["failure_mode"] = self.failure_mode
        return data

    def to_frontend_dict(self) -> dict[str, Any]:
        """Serialize exact shape expected by frontend BenchmarksDrawer.jsx."""
        return {
            "condition": "day_rural" if self.condition == "day" else self.condition,
            "sign_recall_pct": self.sign_recall_pct,
            "vru_precision_pct": self.vru_precision_pct,
            "avg_cv_confidence": self.avg_cv_confidence,
            "avg_visibility_score": self.avg_visibility_score,
            "fallback_rate_pct": self.fallback_rate_pct,
            "failure_mode": self.failure_mode,
        }
