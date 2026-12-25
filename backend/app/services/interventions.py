"""Deterministic IRC/MoRTH-aligned engineering intervention recommender."""

from __future__ import annotations

from typing import Any

_PRIORITY_MAP: dict[str, str] = {
    "CRITICAL": "P1 - Immediate",
    "HIGH": "P2 - Urgent (30 Days)",
    "MEDIUM": "P3 - Standard",
}
_DEFAULT_PRIORITY = "P4 - Routine"


def _match_intervention(cause_upper: str) -> tuple[str, int, str]:
    """Return (recommended_fix, unit_cost_inr, expected_impact) for a cause."""
    if "CURVE" in cause_upper and any(
        k in cause_upper for k in ("NIGHT", "GLARE", "DARK")
    ):
        return (
            "Retro-reflective Chevron Boards (x4) + Solar Road Studs",
            32000,
            "25-35% reduction in night curve overspeeding",
        )
    if any(k in cause_upper for k in ("CURVE", "SPEED_EXCESS", "OVERSPEED", "SPEEDING")):
        return (
            "Retro-reflective Chevron Boards + Transverse Bar Markings",
            18000,
            "20-30% reduction in curve entry speeds",
        )
    if any(k in cause_upper for k in ("NIGHT", "GLARE", "DARK")):
        return (
            "Solar Road Studs + Solar Blinkers",
            24000,
            "30-40% improvement in night delineation",
        )
    if any(
        k in cause_upper
        for k in ("JUNCTION", "VRU", "PEDESTRIAN", "CATTLE", "ANIMAL", "TWO_WHEELER")
    ):
        return (
            "Pedestrian Crossing Markings + 40 km/h Signage + Rumble Strips",
            15000,
            "25-35% reduction in VRU conflict speeds",
        )
    if any(k in cause_upper for k in ("SIGN", "NO_SIGN")):
        return (
            "High-Intensity Grade Speed Limit Signboard",
            6500,
            "15-20% improvement in speed limit compliance",
        )
    if any(k in cause_upper for k in ("RAIN", "FOG", "WET", "VIS")):
        return (
            "Cat-Eye Retro-Reflectors + Anti-Skid Transverse Strips",
            16500,
            "20-25% reduction in wet-weather skidding",
        )
    return (
        "Warning Signage + Retro-Reflective Edge Delineators",
        9500,
        "15-20% reduction in corridor approach risk",
    )


def recommend_interventions(job_id: str, blackspots: list[dict[str, Any]]) -> dict[str, Any]:
    """Map detected blackspots to prioritized road-safety engineering interventions."""
    if not blackspots:
        return {
            "job_id": job_id,
            "total_estimated_cost_inr": 0,
            "items": [],
        }

    items: list[dict[str, Any]] = []
    total_cost = 0

    for idx, bs in enumerate(blackspots, start=1):
        blackspot_id = str(bs.get("blackspot_id") or f"bs_{idx:02d}")
        cause_str = (
            str(bs.get("primary_cause") or bs.get("cause") or "UNSPECIFIED_HAZARD").strip()
            or "UNSPECIFIED_HAZARD"
        )
        cause_upper = cause_str.upper()
        severity_upper = str(bs.get("severity") or "MEDIUM").upper().strip()

        recommended_fix, unit_cost_inr, expected_impact = _match_intervention(cause_upper)
        priority = _PRIORITY_MAP.get(severity_upper, _DEFAULT_PRIORITY)

        total_cost += unit_cost_inr
        items.append(
            {
                "blackspot_id": blackspot_id,
                "cause": cause_str,
                "recommended_fix": recommended_fix,
                "unit_cost_inr": unit_cost_inr,
                "priority": priority,
                "expected_impact": expected_impact,
            }
        )

    return {
        "job_id": job_id,
        "total_estimated_cost_inr": total_cost,
        "items": items,
    }
