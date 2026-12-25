"""Geospatial corridor picker and audit map endpoints."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException

from app import database
from app.schemas import CorridorItem, MapResponse, MapSegment

router = APIRouter(prefix="/api/v1", tags=["geo"])

DEFAULT_CENTER = [20.2961, 85.8245]

# Pre-defined Indian corridors for the map picker
INDIAN_CORRIDORS: list[dict[str, Any]] = [
    {
        "id": "nh16_odisha",
        "name": "NH-16 Rural Odisha (Curve)",
        "center": {"lat": 19.0760, "lon": 72.8777},
        "polyline": [[19.0760, 72.8777], [19.0765, 72.8777], [19.0765, 72.8782]],
    },
    {
        "id": "nh48_mumbai_pune",
        "name": "NH-48 Mumbai-Pune (Night Glare)",
        "center": {"lat": 18.7500, "lon": 73.4000},
        "polyline": [[18.750, 73.400], [18.755, 73.405], [18.760, 73.410]],
    },
    {
        "id": "sh1_kerala",
        "name": "SH-1 Kerala (Rain/Fog)",
        "center": {"lat": 9.9312, "lon": 76.2673},
        "polyline": [[9.9312, 76.2673], [9.9350, 76.2700], [9.9400, 76.2750]],
    },
]


def _to_corridor_item(item: dict[str, Any], idx: int) -> CorridorItem:
    corridor_id = str(item.get("corridor_id") or item.get("id") or f"corridor_{idx}")
    name = str(item.get("name") or item.get("title") or corridor_id)
    polyline = [[float(pt[0]), float(pt[1])] for pt in (item.get("polyline") or [])]

    center = item.get("center")
    if isinstance(center, dict):
        fallback_lat = float(center.get("lat", DEFAULT_CENTER[0]))
        fallback_lon = float(center.get("lon", DEFAULT_CENTER[1]))
    elif isinstance(center, (list, tuple)) and len(center) == 2:
        fallback_lat = float(center[0])
        fallback_lon = float(center[1])
    else:
        fallback_lat, fallback_lon = DEFAULT_CENTER

    start_lat = float(
        item["start_lat"]
        if "start_lat" in item
        else (polyline[0][0] if polyline else fallback_lat)
    )
    start_lon = float(
        item["start_lon"]
        if "start_lon" in item
        else (polyline[0][1] if polyline else fallback_lon)
    )
    end_lat = float(
        item["end_lat"]
        if "end_lat" in item
        else (polyline[-1][0] if polyline else fallback_lat)
    )
    end_lon = float(
        item["end_lon"]
        if "end_lon" in item
        else (polyline[-1][1] if polyline else fallback_lon)
    )

    return CorridorItem(
        corridor_id=corridor_id,
        name=name,
        start_lat=start_lat,
        start_lon=start_lon,
        end_lat=end_lat,
        end_lon=end_lon,
        polyline=polyline,
    )


def _derive_segments_from_timeline(timeline: list[dict[str, Any]]) -> list[MapSegment]:
    if not timeline:
        return []
    if len(timeline) == 1:
        pt = timeline[0]
        coord = [float(pt["lat"]), float(pt["lon"])]
        return [
            MapSegment(
                coords=[coord, coord],
                risk_level=pt.get("risk_level", "SAFE"),
                t_sec=int(pt.get("t_sec", 0)),
            )
        ]

    segments: list[MapSegment] = []
    for prev_pt, curr_pt in zip(timeline, timeline[1:]):
        levels = (prev_pt.get("risk_level", "SAFE"), curr_pt.get("risk_level", "SAFE"))
        if "CRITICAL" in levels:
            risk = "CRITICAL"
        elif "CAUTION" in levels:
            risk = "CAUTION"
        else:
            risk = "SAFE"
        segments.append(
            MapSegment(
                coords=[
                    [float(prev_pt["lat"]), float(prev_pt["lon"])],
                    [float(curr_pt["lat"]), float(curr_pt["lon"])],
                ],
                risk_level=risk,
                t_sec=int(curr_pt.get("t_sec", 0)),
            )
        )
    return segments


@router.get("/geo/corridors", response_model=list[CorridorItem])
async def get_geo_corridors() -> list[CorridorItem]:
    """Return predefined Indian corridors in flat CorridorItem schema."""
    return [
        _to_corridor_item(item, idx)
        for idx, item in enumerate(INDIAN_CORRIDORS, start=1)
    ]


@router.get("/audits/{job_id}/map", response_model=MapResponse)
async def get_audit_map(job_id: str) -> MapResponse:
    """Return risk-colored corridor segments and blackspots for a completed audit."""
    audit = database.get_audit(job_id)
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit job not found")
    if audit["status"] == "failed":
        raise HTTPException(
            status_code=400,
            detail=audit.get("error") or "Audit processing failed",
        )
    if audit["status"] != "completed":
        raise HTTPException(status_code=409, detail="Audit is still processing")

    blackspots = database.get_blackspots(job_id)
    segments = audit.get("segments") or []
    timeline = audit.get("timeline") or []
    if not segments and timeline:
        segments = _derive_segments_from_timeline(timeline)

    center = audit.get("center")
    if not center:
        if segments:
            first_coord = (
                segments[0].coords[0]
                if isinstance(segments[0], MapSegment)
                else segments[0]["coords"][0]
            )
            center = [float(first_coord[0]), float(first_coord[1])]
        elif blackspots:
            center = [float(blackspots[0]["lat"]), float(blackspots[0]["lon"])]
        elif timeline:
            center = [float(timeline[0]["lat"]), float(timeline[0]["lon"])]
        else:
            center = list(DEFAULT_CENTER)

    return MapResponse(
        job_id=job_id,
        center=center,
        segments=segments,
        blackspots=blackspots,
    )
