"""Generate 3 pre-computed Indian corridor presets into backend/storage/presets/.

Creates synthetic 10-second 640x360 animated road scenes (Day Rural, Night Glare,
Monsoon Rain), runs Yash's real CV + physics analyzer (and HUD overlay renderer),
clusters blackspots, saves MP4s + thumbnails + blackspot snapshots + JSONs, and
validates every preset against app.schemas and FastAPI TestClient endpoints.
"""

from __future__ import annotations

import json
import math
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

import cv2
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import database, schemas  # noqa: E402
from app.engine.analyzer import analyze_video  # noqa: E402
from app.engine.annotator import (  # noqa: E402
    draw_hud_overlay,
    resolve_ffmpeg_bin,
    transcode_to_h264,
)
from app.services import interventions, pipeline  # noqa: E402

PRESETS_DIR = BACKEND_DIR / "storage" / "presets"
WIDTH, HEIGHT = 640, 360
FPS = 10.0
DURATION_SEC = 10
NUM_FRAMES = int(FPS * DURATION_SEC)

PRESET_SPECS: list[dict[str, Any]] = [
    {
        "job_id": "preset_01_day_rural",
        "title": "NH-16 Rural Odisha (Curve)",
        "condition": "day_rural",
        "mode": "day",
        "gps_source": "real",
        "synthetic_gps_fallback": False,
        "is_wet_or_low_vis": False,
        "start_lat": 20.2961,
        "start_lon": 85.8245,
        "end_lat": 20.3045,
        "end_lon": 85.8330,
        "curve_windows": [(3, 6, 110.0, 78.0)],
        "base_speed_kmh": 54.0,
        "posted_speed_kmh": 60.0,
    },
    {
        "job_id": "preset_02_night_glare",
        "title": "NH-48 Mumbai-Pune (Night Glare)",
        "condition": "night_glare",
        "mode": "night_glare",
        "gps_source": "interpolated",
        "synthetic_gps_fallback": True,
        "is_wet_or_low_vis": False,
        "start_lat": 18.7500,
        "start_lon": 73.4000,
        "end_lat": 18.7610,
        "end_lon": 73.4120,
        "curve_windows": [(2, 5, 115.0, 74.0), (7, 9, 130.0, 72.0)],
        "base_speed_kmh": 58.0,
        "posted_speed_kmh": 60.0,
    },
    {
        "job_id": "preset_03_rain_low_vis",
        "title": "SH-1 Kerala (Monsoon Rain)",
        "condition": "rain_low_vis",
        "mode": "rain_low_vis",
        "gps_source": "real",
        "synthetic_gps_fallback": False,
        "is_wet_or_low_vis": True,
        "start_lat": 9.9312,
        "start_lon": 76.2673,
        "end_lat": 9.9410,
        "end_lon": 76.2785,
        "curve_windows": [(3, 7, 125.0, 68.0)],
        "base_speed_kmh": 52.0,
        "posted_speed_kmh": 60.0,
    },
]


def _render_road_frame(mode: str, frame_idx: int, total_frames: int) -> np.ndarray:
    """Draw a deterministic animated Indian highway scene for OpenCV."""
    t_frac = frame_idx / max(1, total_frames - 1)
    curve_shift = int(round(55.0 * math.sin(t_frac * math.pi * 1.4)))
    horizon_y = HEIGHT // 2 - 8
    vp_x = WIDTH // 2 + curve_shift

    if mode == "day":
        frame = np.full((HEIGHT, WIDTH, 3), (222, 198, 165), dtype=np.uint8)  # sky BGR
        cv2.rectangle(frame, (0, horizon_y), (WIDTH, HEIGHT), (86, 112, 74), -1)  # shoulder
        road_color = (62, 65, 68)
        lane_color = (232, 232, 224)
        edge_color = (210, 210, 210)
    elif mode == "night_glare":
        frame = np.full((HEIGHT, WIDTH, 3), (12, 12, 18), dtype=np.uint8)
        cv2.rectangle(frame, (0, horizon_y), (WIDTH, HEIGHT), (18, 18, 22), -1)
        road_color = (24, 24, 28)
        lane_color = (165, 165, 155)
        edge_color = (120, 120, 120)
    else:  # rain_low_vis
        frame = np.full((HEIGHT, WIDTH, 3), (178, 182, 186), dtype=np.uint8)
        cv2.rectangle(frame, (0, horizon_y), (WIDTH, HEIGHT), (92, 102, 98), -1)
        road_color = (72, 76, 80)
        lane_color = (200, 204, 204)
        edge_color = (180, 184, 184)

    # Road trapezoid
    road_pts = np.array(
        [
            [60, HEIGHT],
            [vp_x - 36, horizon_y],
            [vp_x + 36, horizon_y],
            [WIDTH - 60, HEIGHT],
        ],
        dtype=np.int32,
    )
    cv2.fillPoly(frame, [road_pts], road_color)
    cv2.line(frame, (68, HEIGHT), (vp_x - 36, horizon_y), edge_color, 3)
    cv2.line(frame, (WIDTH - 68, HEIGHT), (vp_x + 36, horizon_y), edge_color, 3)

    # Animated dashed center lane
    scroll = (frame_idx * 10) % 40
    for d in range(8):
        z0 = (d * 40 + scroll) / 320.0
        z1 = min(1.0, z0 + 0.065)
        if z0 >= 1.0:
            continue
        y0 = int(horizon_y + (HEIGHT - horizon_y) * (z0**1.4))
        y1 = int(horizon_y + (HEIGHT - horizon_y) * (z1**1.4))
        x0 = int(vp_x + (WIDTH // 2 - vp_x) * (z0**1.2))
        x1 = int(vp_x + (WIDTH // 2 - vp_x) * (z1**1.2))
        thickness = max(2, int(2 + z1 * 5))
        cv2.line(frame, (x0, y0), (x1, y1), lane_color, thickness)

    if mode == "day":
        # Roadside chevron sign marker on curve
        sign_x = min(WIDTH - 55, max(55, vp_x + 95))
        sign_y = horizon_y - 28
        cv2.rectangle(frame, (sign_x, sign_y), (sign_x + 28, sign_y + 34), (20, 40, 210), -1)
        cv2.rectangle(frame, (sign_x + 4, sign_y + 4), (sign_x + 24, sign_y + 30), (240, 240, 240), 2)
        cv2.rectangle(frame, (sign_x + 12, sign_y + 34), (sign_x + 16, sign_y + 68), (90, 90, 90), -1)
    elif mode == "night_glare":
        # Strong oncoming headlamp glare so CV visibility drops & triggers fallback
        pulse = int(12 * math.sin(frame_idx * 0.25))
        r_outer = 62 + pulse
        r_core = 36 + pulse // 2
        glare_layer = np.zeros_like(frame)
        cv2.circle(glare_layer, (vp_x - 35, horizon_y + 22), r_outer, (255, 255, 245), -1)
        cv2.circle(glare_layer, (vp_x + 35, horizon_y + 22), r_outer, (255, 255, 245), -1)
        glare_layer = cv2.GaussianBlur(glare_layer, (51, 51), 22)
        frame = cv2.addWeighted(frame, 1.0, glare_layer, 0.95, 0.0)
        cv2.circle(frame, (vp_x - 35, horizon_y + 22), r_core, (255, 255, 255), -1)
        cv2.circle(frame, (vp_x + 35, horizon_y + 22), r_core, (255, 255, 255), -1)
    else:  # rain_low_vis
        rng = np.random.default_rng(1000 + frame_idx)
        for _ in range(95):
            rx = int(rng.integers(0, WIDTH))
            ry = int(rng.integers(0, HEIGHT))
            rlen = int(rng.integers(14, 30))
            cv2.line(frame, (rx, ry), (rx - rlen // 3, ry + rlen), (215, 220, 225), 1)
        veil = np.full_like(frame, (186, 188, 190))
        frame = cv2.addWeighted(frame, 0.42, veil, 0.58, 0.0)
        frame = cv2.GaussianBlur(frame, (9, 9), 2.5)

    return frame


def _write_raw_video(spec: dict[str, Any], dest: Path) -> None:
    writer = cv2.VideoWriter(
        str(dest),
        cv2.VideoWriter_fourcc(*"mp4v"),
        FPS,
        (WIDTH, HEIGHT),
    )
    if not writer.isOpened():
        raise RuntimeError(f"Could not open VideoWriter for {dest}")
    try:
        for i in range(NUM_FRAMES):
            writer.write(_render_road_frame(spec["mode"], i, NUM_FRAMES))
    finally:
        writer.release()


def _build_geo_payload(spec: dict[str, Any]) -> dict[str, Any]:
    points: list[dict[str, Any]] = []
    for t in range(DURATION_SEC):
        frac = t / max(1, DURATION_SEC - 1)
        lat = round(spec["start_lat"] + (spec["end_lat"] - spec["start_lat"]) * frac, 6)
        lon = round(spec["start_lon"] + (spec["end_lon"] - spec["start_lon"]) * frac, 6)
        curve_radius_m = 900.0
        actual_speed_kmh = float(spec["base_speed_kmh"])
        for c_start, c_end, c_rad, c_spd in spec["curve_windows"]:
            if c_start <= t <= c_end:
                curve_radius_m = float(c_rad)
                actual_speed_kmh = float(c_spd)
                break
        points.append(
            {
                "t_sec": t,
                "lat": lat,
                "lon": lon,
                "actual_speed_kmh": actual_speed_kmh,
                "posted_speed_kmh": float(spec["posted_speed_kmh"]),
                "curve_radius_m": curve_radius_m,
                "is_wet_or_low_vis": bool(spec["is_wet_or_low_vis"]),
                "synthetic_gps_fallback": bool(spec["synthetic_gps_fallback"]),
            }
        )
    return {
        "gps_source": spec["gps_source"],
        "synthetic_gps_fallback": bool(spec["synthetic_gps_fallback"]),
        "is_wet_or_low_vis": bool(spec["is_wet_or_low_vis"]),
        "timeline": points,
    }


def _has_ffmpeg() -> bool:
    try:
        resolve_ffmpeg_bin()
        return True
    except FileNotFoundError:
        return False


def _render_annotated_video(
    raw_mp4: Path,
    dest_mp4: Path,
    result_timeline_objs: list[Any],
    use_h264: bool,
) -> None:
    tmp_mp4 = dest_mp4.with_name(f".{dest_mp4.stem}_raw_tmp.mp4")
    target = tmp_mp4 if use_h264 else dest_mp4

    cap = cv2.VideoCapture(str(raw_mp4))
    writer = cv2.VideoWriter(
        str(target),
        cv2.VideoWriter_fourcc(*"mp4v"),
        FPS,
        (WIDTH, HEIGHT),
    )
    try:
        idx = 0
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t_sec = min(len(result_timeline_objs) - 1, int(idx // FPS))
            hud = draw_hud_overlay(frame, result_timeline_objs[t_sec])
            writer.write(hud)
            idx += 1
    finally:
        writer.release()
        cap.release()

    if use_h264:
        transcode_to_h264(tmp_mp4, dest_mp4, remove_raw=True)


def _save_thumbnail_and_snapshots(
    annotated_mp4: Path,
    job_id: str,
    blackspots: list[dict[str, Any]],
) -> None:
    cap = cv2.VideoCapture(str(annotated_mp4))
    try:
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        thumb_frame_idx = max(0, min(total_frames - 1, total_frames // 2))
        cap.set(cv2.CAP_PROP_POS_FRAMES, thumb_frame_idx)
        ok, frame = cap.read()
        if ok and frame is not None:
            cv2.imwrite(str(PRESETS_DIR / f"{job_id}_thumb.jpg"), frame)

        for bs in blackspots:
            bs_id = bs["blackspot_id"]
            mid_sec = (float(bs["start_sec"]) + float(bs["end_sec"])) / 2.0
            cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, mid_sec * 1000.0))
            ok, snap = cap.read()
            if not ok or snap is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, thumb_frame_idx)
                ok, snap = cap.read()
            if ok and snap is not None:
                snap_name = f"{job_id}_{bs_id}.jpg"
                if cv2.imwrite(str(PRESETS_DIR / snap_name), snap):
                    bs["snapshot_url"] = f"/static/presets/{snap_name}"
                else:
                    bs["snapshot_url"] = None
            else:
                bs["snapshot_url"] = None
    finally:
        cap.release()


def generate_all() -> list[dict[str, Any]]:
    PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    use_h264 = _has_ffmpeg()
    print(f"Generating 3 presets into {PRESETS_DIR} (ffmpeg H.264={'ON' if use_h264 else 'OFF (mp4v)'})")

    index_cards: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory() as tmp_root:
        tmp_dir = Path(tmp_root)
        for spec in PRESET_SPECS:
            job_id = spec["job_id"]
            raw_mp4 = tmp_dir / f"{job_id}_raw.mp4"
            _write_raw_video(spec, raw_mp4)

            geo_payload = _build_geo_payload(spec)
            engine_result = analyze_video(
                video_path=raw_mp4,
                geo_timeline=geo_payload,
                output_dir=tmp_dir,
                job_id=job_id,
                is_wet_or_low_vis=spec["is_wet_or_low_vis"],
                synthetic_gps_fallback=spec["synthetic_gps_fallback"],
                gps_source=spec["gps_source"],
                render_video=False,
                save_critical_snapshots=False,
            )

            out_mp4 = PRESETS_DIR / f"{job_id}.mp4"
            _render_annotated_video(raw_mp4, out_mp4, engine_result.timeline, use_h264=use_h264)

            raw_dict = engine_result.to_dict()
            timeline = [
                pipeline._normalize_timeline_point(
                    pt, default_synthetic_gps_fallback=spec["synthetic_gps_fallback"]
                )
                for pt in raw_dict["timeline"]
            ]
            summary = pipeline._normalize_summary(
                raw_dict["summary"], timeline, spec["synthetic_gps_fallback"]
            )
            segments, blackspots, center = pipeline._run_clustering_stage(timeline)
            _save_thumbnail_and_snapshots(out_mp4, job_id, blackspots)

            preset_json = {
                "job_id": job_id,
                "title": spec["title"],
                "condition": spec["condition"],
                "distance_km": summary["distance_km"],
                "duration_sec": summary["duration_sec"],
                "thumbnail_url": f"/static/presets/{job_id}_thumb.jpg",
                "video_url": f"/static/presets/{job_id}.mp4",
                "gps_source": spec["gps_source"],
                "synthetic_gps_fallback": bool(spec["synthetic_gps_fallback"]),
                "summary": summary,
                "timeline": timeline,
                "segments": segments,
                "center": center,
                "blackspots": blackspots,
            }

            # Validate against frozen Pydantic v2 contracts
            card = schemas.PresetCard(**preset_json)
            schemas.TelemetryResponse(**preset_json)
            schemas.MapResponse(
                job_id=job_id,
                center=center,
                segments=segments,
                blackspots=blackspots,
            )
            interv_payload = interventions.recommend_interventions(job_id, blackspots)
            schemas.InterventionsResponse(**interv_payload)

            json_path = PRESETS_DIR / f"{job_id}.json"
            json_path.write_text(json.dumps(preset_json, indent=2), encoding="utf-8")
            index_cards.append(card.model_dump())

            fallback_frames = sum(1 for p in timeline if p["fallback_active"])
            print(
                f"  [OK] {job_id}: blackspots={len(blackspots)}, "
                f"critical_s={summary['critical_seconds']}, "
                f"fallback_frames={fallback_frames}/{len(timeline)}, "
                f"avg_vis={round(sum(p['visibility_score'] for p in timeline)/len(timeline), 1)}, "
                f"cost=INR {interv_payload['total_estimated_cost_inr']}"
            )

    (PRESETS_DIR / "presets_index.json").write_text(
        json.dumps(index_cards, indent=2), encoding="utf-8"
    )
    return index_cards


def verify_via_api() -> None:
    from fastapi.testclient import TestClient

    from app.main import app, hydrate_presets

    database.init_db()
    hydrated = hydrate_presets()
    print(f"Hydrated {hydrated} presets into SQLite.")

    with TestClient(app) as client:
        presets_resp = client.get("/api/v1/presets")
        assert presets_resp.status_code == 200, presets_resp.text
        presets = presets_resp.json()
        assert len(presets) == 3, f"Expected 3 presets, got {len(presets)}"
        for p in presets:
            schemas.PresetCard(**p)
            jid = p["job_id"]
            for suffix, model in (
                ("telemetry", schemas.TelemetryResponse),
                ("map", schemas.MapResponse),
                ("interventions", schemas.InterventionsResponse),
                ("export", schemas.ExportAuditResponse),
            ):
                r = client.get(f"/api/v1/audits/{jid}/{suffix}")
                assert r.status_code == 200, f"{jid}/{suffix} -> {r.status_code}: {r.text}"
                model(**r.json())
        print("API verification passed: all 3 presets returned 200 OK across all endpoints.")


if __name__ == "__main__":
    generate_all()
    verify_via_api()
