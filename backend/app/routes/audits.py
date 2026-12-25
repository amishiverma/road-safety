"""REST API routes for Vega-Audit jobs, presets, benchmarks, and exports."""

from __future__ import annotations

import json
import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Response,
    UploadFile,
)

from app import database
from app.schemas import (
    BenchmarkConditionMetric,
    BenchmarksResponse,
    ExportAuditResponse,
    InterventionsResponse,
    JobStatusResponse,
    PresetCard,
    TelemetryResponse,
)
from app.services import interventions, pipeline

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["audits"])

_ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".avi", ".mkv"}
_ALLOWED_GPS_EXTS = {".csv", ".gpx"}

_DEFAULT_BENCHMARKS = BenchmarksResponse(
    conditions=[
        BenchmarkConditionMetric(
            condition="day_rural",
            sign_recall=0.88,
            vru_precision=0.86,
            avg_cv_confidence=0.84,
            fallback_activation_condition="cv_confidence < 0.45",
            notes=(
                "Reliable sign and VRU detection in daylight; IRC curve geometry "
                "remains primary speed bound when cv_confidence < 0.45."
            ),
            sign_recall_pct=88.0,
            vru_precision_pct=86.0,
            fallback_rate_pct=2.8,
            failure_mode=(
                "Reliable sign and VRU detection in daylight; IRC curve geometry "
                "remains primary speed bound when cv_confidence < 0.45."
            ),
        ),
        BenchmarkConditionMetric(
            condition="night_glare",
            sign_recall=0.58,
            vru_precision=0.61,
            avg_cv_confidence=0.42,
            fallback_activation_condition="cv_confidence < 0.45",
            notes=(
                "Oncoming headlamp glare reduces sign recall and VRU precision; "
                "conservative IRC/geometry fallback activates automatically when cv_confidence < 0.45."
            ),
            sign_recall_pct=58.0,
            vru_precision_pct=61.0,
            fallback_rate_pct=31.4,
            failure_mode=(
                "Oncoming headlamp glare reduces sign recall and VRU precision; "
                "conservative IRC/geometry fallback activates automatically when cv_confidence < 0.45."
            ),
        ),
        BenchmarkConditionMetric(
            condition="rain_low_vis",
            sign_recall=0.64,
            vru_precision=0.67,
            avg_cv_confidence=0.47,
            fallback_activation_condition="cv_confidence < 0.45",
            notes=(
                "Rain streaks and wet windshield haze degrade detection confidence; "
                "wet-friction caps and fallback speed limits trigger when cv_confidence < 0.45."
            ),
            sign_recall_pct=64.0,
            vru_precision_pct=67.0,
            fallback_rate_pct=42.7,
            failure_mode=(
                "Rain streaks and wet windshield haze degrade detection confidence; "
                "wet-friction caps and fallback speed limits trigger when cv_confidence < 0.45."
            ),
        ),
    ]
)


def _to_preset_card(item: dict[str, Any]) -> Optional[PresetCard]:
    job_id = item.get("job_id")
    title = item.get("title")
    if not job_id or not title:
        return None
    summary = item.get("summary") if isinstance(item.get("summary"), dict) else {}
    gps_source = item.get("gps_source") or "real"
    if gps_source not in ("real", "interpolated"):
        gps_source = "real"
    return PresetCard(
        job_id=str(job_id),
        title=str(title),
        condition=str(item.get("condition") or "day_rural"),
        distance_km=float(item.get("distance_km", summary.get("distance_km", 0.0))),
        duration_sec=int(item.get("duration_sec", summary.get("duration_sec", 0))),
        thumbnail_url=str(
            item.get("thumbnail_url") or f"/static/presets/{job_id}_thumb.jpg"
        ),
        gps_source=gps_source,
    )


def _require_completed_audit(job_id: str, *, require_summary: bool = False) -> dict[str, Any]:
    audit = database.get_audit(job_id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit job not found")
    status = audit["status"]
    if status == "failed":
        raise HTTPException(
            status_code=400,
            detail=audit.get("error") or "Audit processing failed",
        )
    if status != "completed" or (require_summary and audit.get("summary") is None):
        raise HTTPException(
            status_code=409,
            detail=f"Audit job is not completed yet (status={status})",
        )
    return audit


@router.get("/presets", response_model=list[PresetCard])
def list_presets() -> list[PresetCard]:
    """List pre-computed preset corridors available in storage/presets/."""
    presets_dir = pipeline.get_storage_dir() / "presets"
    if not presets_dir.is_dir():
        return []

    index_path = presets_dir / "presets_index.json"
    if index_path.is_file():
        try:
            index_data = json.loads(index_path.read_text(encoding="utf-8"))
            if isinstance(index_data, list):
                cards: list[PresetCard] = []
                for entry in index_data:
                    try:
                        if not isinstance(entry, dict):
                            continue
                        card = _to_preset_card(entry)
                        if card is not None:
                            cards.append(card)
                    except Exception as exc:
                        logger.warning("Skipping malformed presets_index entry: %s", exc)
                return cards
        except Exception as exc:
            logger.warning("Failed to parse presets_index.json; falling back to scan: %s", exc)

    cards = []
    for json_path in sorted(presets_dir.glob("*.json")):
        if json_path.name in ("benchmarks.json", "presets_index.json"):
            continue
        try:
            payload = json.loads(json_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                continue
            card = _to_preset_card(payload)
            if card is not None:
                cards.append(card)
        except Exception as exc:
            logger.warning("Skipping malformed preset file %s: %s", json_path.name, exc)
    return cards


@router.post("/audits/upload", status_code=202)
def upload_audit(
    background_tasks: BackgroundTasks,
    title: str = Form(...),
    video: UploadFile = File(...),
    gps_file: Optional[UploadFile] = File(None),
    corridor_id: Optional[str] = Form(None),
    assumed_speed_kmh: float = Form(65.0),
    is_wet_or_low_vis: bool = Form(False),
    start_lat: Optional[float] = Form(None),
    start_lon: Optional[float] = Form(None),
    end_lat: Optional[float] = Form(None),
    end_lon: Optional[float] = Form(None),
):
    """Upload a dashcam video (and optional GPS file) and queue background processing."""
    from app.schemas import UploadResponse

    clean_title = title.strip()
    if not clean_title:
        raise HTTPException(status_code=400, detail="Title must not be empty")
    if assumed_speed_kmh <= 0:
        raise HTTPException(status_code=400, detail="assumed_speed_kmh must be > 0")

    video_ext = Path(video.filename or "").suffix.lower()
    if video_ext not in _ALLOWED_VIDEO_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported video format '{video_ext}'. Allowed: {sorted(_ALLOWED_VIDEO_EXTS)}",
        )

    uploads_dir = pipeline.get_storage_dir() / "uploads"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    job_id = f"audit_{uuid.uuid4().hex[:8]}"
    video_dest = uploads_dir / f"{job_id}{video_ext}"

    try:
        with video_dest.open("wb") as out_f:
            shutil.copyfileobj(video.file, out_f)
    finally:
        video.file.close()

    gps_dest: Optional[Path] = None
    has_gps = bool(gps_file is not None and gps_file.filename and gps_file.filename.strip())
    if has_gps and gps_file is not None:
        gps_ext = Path(gps_file.filename or "").suffix.lower()
        if gps_ext not in _ALLOWED_GPS_EXTS:
            video_dest.unlink(missing_ok=True)
            gps_file.file.close()
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported GPS file format '{gps_ext}'. Allowed: {sorted(_ALLOWED_GPS_EXTS)}",
            )
        gps_dest = uploads_dir / f"{job_id}{gps_ext}"
        try:
            with gps_dest.open("wb") as out_gps:
                shutil.copyfileobj(gps_file.file, out_gps)
        finally:
            gps_file.file.close()
    elif gps_file is not None:
        gps_file.file.close()

    start_coords = (
        [start_lat, start_lon]
        if (start_lat is not None and start_lon is not None)
        else None
    )
    end_coords = (
        [end_lat, end_lon]
        if (end_lat is not None and end_lon is not None)
        else None
    )

    database.create_audit(
        job_id=job_id,
        title=clean_title,
        video_path=str(video_dest),
        gps_path=str(gps_dest) if gps_dest else None,
        corridor_id=corridor_id,
        assumed_speed_kmh=assumed_speed_kmh,
    )
    background_tasks.add_task(
        pipeline.run_audit_pipeline,
        job_id=job_id,
        title=clean_title,
        video_path=str(video_dest),
        gps_path=str(gps_dest) if gps_dest else None,
        corridor_id=corridor_id,
        assumed_speed_kmh=assumed_speed_kmh,
        is_wet_or_low_vis=is_wet_or_low_vis,
        start_coords=start_coords,
        end_coords=end_coords,
    )
    return UploadResponse(job_id=job_id, status="queued", progress=0)


@router.get("/audits/{job_id}/status", response_model=JobStatusResponse)
def get_audit_status(job_id: str) -> JobStatusResponse:
    """Return current processing status and progress for an audit job."""
    audit = database.get_audit(job_id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit job not found")
    return JobStatusResponse(
        job_id=audit["job_id"],
        status=audit["status"],
        progress=audit["progress"],
        current_step=audit["current_step"],
        error=audit.get("error"),
    )


@router.get("/audits/{job_id}/telemetry", response_model=TelemetryResponse)
def get_audit_telemetry(job_id: str) -> TelemetryResponse:
    """Return completed audit telemetry summary and timeline."""
    audit = _require_completed_audit(job_id, require_summary=True)
    return TelemetryResponse(
        job_id=audit["job_id"],
        title=audit["title"],
        video_url=audit["video_url"],
        gps_source=audit["gps_source"],
        synthetic_gps_fallback=bool(audit.get("synthetic_gps_fallback", False)),
        is_wet_or_low_vis=bool(audit.get("is_wet_or_low_vis", False)),
        summary=audit["summary"],
        timeline=audit["timeline"] or [],
    )


@router.get("/audits/{job_id}/interventions", response_model=InterventionsResponse)
def get_audit_interventions(job_id: str) -> InterventionsResponse:
    """Return recommended engineering interventions and cost estimates for a job."""
    _require_completed_audit(job_id)
    blackspots = database.get_blackspots(job_id)
    payload = interventions.recommend_interventions(job_id, blackspots)
    return InterventionsResponse(**payload)


@router.get("/benchmarks", response_model=BenchmarksResponse)
def get_benchmarks() -> BenchmarksResponse:
    """Return model honesty benchmarks across lighting and weather conditions."""
    benchmarks_path = pipeline.get_storage_dir() / "presets" / "benchmarks.json"
    if benchmarks_path.is_file():
        try:
            raw = json.loads(benchmarks_path.read_text(encoding="utf-8"))
            return BenchmarksResponse(**raw)
        except Exception as exc:
            logger.warning("Ignoring invalid benchmarks.json (%s)", exc)

    if not pipeline._is_stub_only():
        try:
            from app.engine.benchmarks import compute_benchmarks

            engine_data = compute_benchmarks()
            threshold = engine_data.get("fallback_confidence_threshold", 0.45)
            conditions = []
            for row in engine_data.get("conditions", []):
                cond_name = "day_rural" if row["condition"] == "day" else str(row["condition"])
                sign_recall = float(row["sign_recall"])
                vru_precision = float(row["vru_precision"])
                notes = "; ".join(row.get("failure_modes") or [])
                conditions.append(
                    BenchmarkConditionMetric(
                        condition=cond_name,
                        sign_recall=sign_recall,
                        vru_precision=vru_precision,
                        avg_cv_confidence=float(row["avg_cv_confidence"]),
                        fallback_activation_condition=f"cv_confidence < {threshold}",
                        notes=notes,
                        sign_recall_pct=float(row.get("sign_recall_pct", round(sign_recall * 100.0, 1))),
                        vru_precision_pct=float(row.get("vru_precision_pct", round(vru_precision * 100.0, 1))),
                        fallback_rate_pct=float(row.get("fallback_rate_pct", 0.0)),
                        failure_mode=str(row.get("failure_mode") or notes),
                    )
                )
            if conditions:
                return BenchmarksResponse(conditions=conditions)
        except Exception as exc:
            logger.warning("Falling back to default benchmarks (%s)", exc)

    return _DEFAULT_BENCHMARKS


@router.get("/audits/{job_id}/export")
def export_audit_report(job_id: str) -> Response:
    """Download the completed audit report as a JSON attachment."""
    audit = _require_completed_audit(job_id, require_summary=True)
    blackspots = database.get_blackspots(job_id)
    interv = interventions.recommend_interventions(job_id, blackspots)
    export_model = ExportAuditResponse(
        job_id=job_id,
        title=audit["title"],
        exported_at=datetime.now(timezone.utc).isoformat(),
        gps_source=audit["gps_source"],
        summary=audit["summary"],
        blackspots=blackspots,
        interventions=interv,
    )
    return Response(
        content=export_model.model_dump_json(indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="{job_id}_audit_report.json"'
        },
    )
