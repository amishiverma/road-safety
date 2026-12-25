"""Frozen Pydantic v2 API and internal contract schemas for Vega-Audit."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class PresetCard(BaseModel):
    job_id: str
    title: str
    condition: str
    distance_km: float
    duration_sec: int
    thumbnail_url: str
    gps_source: Literal["real", "interpolated"] = "real"


class CorridorItem(BaseModel):
    corridor_id: str
    name: str
    start_lat: float
    start_lon: float
    end_lat: float
    end_lon: float
    polyline: list[list[float]]


class UploadResponse(BaseModel):
    job_id: str
    status: Literal["queued"]
    progress: int = 0


class JobStatusResponse(BaseModel):
    job_id: str
    status: Literal["queued", "processing", "completed", "failed"]
    progress: int
    current_step: str
    error: Optional[str] = None


class GeoTimelinePoint(BaseModel):
    """Internal contract: Tanishq (geo) -> Yash (engine)."""

    t_sec: int
    lat: float
    lon: float
    actual_speed_kmh: float
    posted_speed_kmh: float
    curve_radius_m: float
    is_wet_or_low_vis: bool = False
    synthetic_gps_fallback: bool = False


class TelemetrySummary(BaseModel):
    distance_km: float
    duration_sec: int
    avg_actual_speed_kmh: float
    avg_safe_speed_kmh: float
    critical_seconds: int
    safety_score: int
    fallback_triggered_pct: float
    synthetic_gps_fallback: bool = False


class TimelinePoint(BaseModel):
    t_sec: int
    lat: float
    lon: float
    actual_speed_kmh: float
    posted_speed_kmh: float
    safe_speed_kmh: float
    curve_radius_m: float
    visibility_score: int
    condition: str
    cv_confidence: float
    fallback_active: bool
    is_wet_or_low_vis: bool = False
    synthetic_gps_fallback: bool = False
    detections: list[str] = Field(default_factory=list)
    risk_level: Literal["SAFE", "CAUTION", "CRITICAL"]


class TelemetryResponse(BaseModel):
    job_id: str
    title: str
    video_url: str
    gps_source: Literal["real", "interpolated"] = "real"
    synthetic_gps_fallback: bool = False
    is_wet_or_low_vis: bool = False
    summary: TelemetrySummary
    timeline: list[TimelinePoint]


class MapSegment(BaseModel):
    coords: list[list[float]]
    risk_level: Literal["SAFE", "CAUTION", "CRITICAL"]
    t_sec: int


class BlackspotItem(BaseModel):
    blackspot_id: str
    lat: float
    lon: float
    start_sec: int
    end_sec: int
    peak_speed_excess_kmh: float
    primary_cause: str
    severity: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    description: str
    snapshot_url: Optional[str] = None


class MapResponse(BaseModel):
    job_id: str
    center: list[float]
    segments: list[MapSegment]
    blackspots: list[BlackspotItem]


class InterventionItem(BaseModel):
    blackspot_id: str
    cause: str
    recommended_fix: str
    unit_cost_inr: int
    priority: str
    expected_impact: str


class InterventionsResponse(BaseModel):
    job_id: str
    total_estimated_cost_inr: int
    items: list[InterventionItem]


class BenchmarkConditionMetric(BaseModel):
    condition: str
    sign_recall: float
    vru_precision: float
    avg_cv_confidence: float
    fallback_activation_condition: str
    notes: str
    sign_recall_pct: Optional[float] = None
    vru_precision_pct: Optional[float] = None
    fallback_rate_pct: Optional[float] = None
    failure_mode: Optional[str] = None


class BenchmarksResponse(BaseModel):
    conditions: list[BenchmarkConditionMetric]


class ExportAuditResponse(BaseModel):
    job_id: str
    title: str
    exported_at: str
    gps_source: Literal["real", "interpolated"] = "real"
    summary: TelemetrySummary
    blackspots: list[BlackspotItem]
    interventions: InterventionsResponse
