"""Shared pytest fixtures for engine unit and integration tests."""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def make_synthetic_frame(
    *,
    width: int = 640,
    height: int = 360,
    bgr: tuple[int, int, int] = (120, 130, 125),
) -> np.ndarray:
    """Create a deterministic BGR frame for CV/annotator tests."""
    frame = np.full((height, width, 3), bgr, dtype=np.uint8)
    # Draw road markings / lane lines for edge & contrast structure.
    cv2.rectangle(frame, (0, height // 2), (width, height), (55, 55, 55), -1)
    cv2.line(frame, (width // 2 - 120, height), (width // 2 - 20, height // 2 + 10), (220, 220, 220), 4)
    cv2.line(frame, (width // 2 + 120, height), (width // 2 + 20, height // 2 + 10), (220, 220, 220), 4)
    return frame


@pytest.fixture
def sample_geo_points() -> list[dict]:
    """Return a 4-second Odisha NH-16-like flat geo_timeline fixture."""
    return [
        {
            "t_sec": 0,
            "lat": 20.2961,
            "lon": 85.8245,
            "actual_speed_kmh": 54.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 420.0,
            "is_junction": False,
            "is_curve": False,
        },
        {
            "t_sec": 1,
            "lat": 20.2962,
            "lon": 85.8246,
            "actual_speed_kmh": 68.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 120.0,
            "is_junction": True,
            "is_curve": True,
        },
        {
            "t_sec": 2,
            "lat": 20.2963,
            "lon": 85.8247,
            "actual_speed_kmh": 72.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": 115.0,
            "is_junction": False,
            "is_curve": True,
        },
        {
            "t_sec": 3,
            "lat": 20.2964,
            "lon": 85.8248,
            "actual_speed_kmh": 58.0,
            "posted_speed_kmh": 60.0,
            "curve_radius_m": None,
            "is_junction": False,
            "is_curve": False,
        },
    ]


@pytest.fixture
def outputs_dir(tmp_path: Path) -> Path:
    """Isolated temporary storage/outputs directory for tests."""
    out = tmp_path / "storage" / "outputs"
    out.mkdir(parents=True, exist_ok=True)
    return out
