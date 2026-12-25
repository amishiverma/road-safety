"""Tests for backend/app/services/interventions.py."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import database, schemas  # noqa: E402
from app.services.interventions import recommend_interventions  # noqa: E402


def test_compound_curve_and_night_glare() -> None:
    res = recommend_interventions(
        "job_compound",
        [
            {
                "blackspot_id": "bs_01",
                "primary_cause": "SHARP_CURVE_AND_NIGHT_GLARE",
                "severity": "CRITICAL",
            }
        ],
    )
    model = schemas.InterventionsResponse(**res)
    assert model.total_estimated_cost_inr == 32000
    assert model.items[0].priority == "P1 - Immediate"
    assert model.items[0].recommended_fix == "Retro-reflective Chevron Boards (x4) + Solar Road Studs"


def test_all_remaining_cause_categories() -> None:
    blackspots = [
        {"blackspot_id": "b1", "primary_cause": "SHARP_CURVE", "severity": "HIGH"},
        {"blackspot_id": "b2", "primary_cause": "NIGHT_GLARE", "severity": "MEDIUM"},
        {"blackspot_id": "b3", "primary_cause": "JUNCTION_VRU_CONFLICT", "severity": "LOW"},
        {"blackspot_id": "b4", "primary_cause": "NO_SIGN_DETECTED", "severity": "HIGH"},
        {"blackspot_id": "b5", "primary_cause": "RAIN_LOW_VISIBILITY", "severity": "CRITICAL"},
    ]
    res = recommend_interventions("job_cats", blackspots)
    model = schemas.InterventionsResponse(**res)

    assert [item.unit_cost_inr for item in model.items] == [18000, 24000, 15000, 6500, 16500]
    assert [item.priority for item in model.items] == [
        "P2 - Urgent (30 Days)",
        "P3 - Standard",
        "P4 - Routine",
        "P2 - Urgent (30 Days)",
        "P1 - Immediate",
    ]
    assert model.total_estimated_cost_inr == 80000


def test_worst_case_inputs_and_empty_list() -> None:
    empty_res = recommend_interventions("job_empty", [])
    assert empty_res == {"job_id": "job_empty", "total_estimated_cost_inr": 0, "items": []}
    assert schemas.InterventionsResponse(**empty_res).total_estimated_cost_inr == 0

    edge_res = recommend_interventions(
        "job_edge",
        [
            {"primary_cause": None, "severity": "critical"},
            {"blackspot_id": "b_empty", "primary_cause": "", "severity": "EXTREME"},
            {"blackspot_id": "b_rand", "primary_cause": "RANDOM_CORRIDOR_EVENT"},
        ],
    )
    model = schemas.InterventionsResponse(**edge_res)
    assert [item.blackspot_id for item in model.items] == ["bs_01", "b_empty", "b_rand"]
    assert [item.cause for item in model.items] == [
        "UNSPECIFIED_HAZARD",
        "UNSPECIFIED_HAZARD",
        "RANDOM_CORRIDOR_EVENT",
    ]
    assert [item.unit_cost_inr for item in model.items] == [9500, 9500, 9500]
    assert [item.priority for item in model.items] == [
        "P1 - Immediate",
        "P4 - Routine",
        "P3 - Standard",
    ]
    assert model.total_estimated_cost_inr == 28500


def test_database_integration_with_interventions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("VEGA_DB_PATH", str(tmp_path / "test_int.db"))
    database.init_db()

    job_id = "job_db_int"
    database.create_audit(job_id=job_id, title="DB Integration Corridor")
    database.save_audit_results(
        job_id=job_id,
        video_url="/static/outputs/job_db_int.mp4",
        gps_source="real",
        synthetic_gps_fallback=False,
        summary={
            "distance_km": 1.0,
            "duration_sec": 10,
            "avg_actual_speed_kmh": 60.0,
            "avg_safe_speed_kmh": 45.0,
            "critical_seconds": 3,
            "safety_score": 70,
            "fallback_triggered_pct": 0.0,
            "synthetic_gps_fallback": False,
        },
        timeline=[],
        segments=[],
        center=[20.2961, 85.8245],
        blackspots=[
            {
                "blackspot_id": "bs_db_1",
                "lat": 20.2961,
                "lon": 85.8245,
                "start_sec": 2,
                "end_sec": 5,
                "peak_speed_excess_kmh": 18.0,
                "primary_cause": "SHARP_CURVE_AND_NIGHT_GLARE",
                "severity": "CRITICAL",
                "description": "Unlit sharp bend.",
                "snapshot_url": None,
            }
        ],
    )

    stored_bs = database.get_blackspots(job_id)
    res = recommend_interventions(job_id, stored_bs)
    model = schemas.InterventionsResponse(**res)
    assert model.job_id == job_id
    assert model.total_estimated_cost_inr == 32000
    assert model.items[0].blackspot_id == "bs_db_1"
    assert model.items[0].priority == "P1 - Immediate"
