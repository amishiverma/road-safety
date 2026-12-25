# project_board.md — Yash (`backend/app/engine/`)

## Ownership & Hard Constraints
- **Write scope**: `backend/app/engine/` and `backend/tests/engine/` only (plus `backend/requirements-engine.txt`). Zero edits to `schemas.py`, `main.py`, `database.py`, `routes/`, `services/`, `geo/`, `frontend/`.
- **Storage rule (Team Sync override)**: No `storage/presets/`. Write annotated MP4s and blackspot JPEG snapshots strictly to `backend/storage/outputs/` (served at `/static/outputs/...`).
- **4 Locked Contract Fields**:
  - `gps_source`: `"real"` | `"interpolated"` (telemetry)
  - `synthetic_gps_fallback`: `bool` (pass through from `geo_timeline` to telemetry JSON)
  - `snapshot_url`: `str` (saved JPEG frame URL under `/static/outputs/...`)
  - `is_wet_or_low_vis`: `bool` (consume from `geo_timeline` for physics/visibility, pass through to telemetry JSON)
- **Purity**: Zero FastAPI / SQLite / HTTP imports inside `backend/app/engine/`.

## Environment Snapshot
- Python: `3.12.10`
- FFmpeg: `C:\ffmpeg-8.0.1-full_build\bin\ffmpeg.exe`
- Installed: `cv2`, `numpy`, `torch` (`2.10.0+cu126`), `PIL`, `pydantic`
- Missing (install in Phase 0 after approval): `ultralytics`, `pytest`

## Phase Plan (Gated by Unit + Integration Tests)

| Phase | Module(s) | Scope | Gate Tests (Unit + Integration) | Status |
|---|---|---|---|---|
| 0 | `engine/__init__.py`, `engine/contracts.py`, `requirements-engine.txt`, `tests/engine/conftest.py` | Install deps (`ultralytics`, `pytest`), lock pure-Python dataclasses/adapters normalizing `geo_timeline` (flat or wrapped) and 4 locked fields | Import-isolation test (no FastAPI/DB), contract adapter unit tests, synthetic test-video/frame fixture smoke test | DONE (17/17 passed) |
| 1 | `engine/safe_speed.py` | IRC curve speed ($V = 3.6\sqrt{gR(e+f)}$, $e=0.07$, $f=0.15$ dry / $0.10$ wet), exact SSD solver ($t_r=2.5\text{ s}$), `is_wet_or_low_vis` switching, VRU/cattle/unmarked-junction multipliers, `cv_confidence < 0.45` fallback cap, `risk_level` (`SAFE`/`CAUTION`/`CRITICAL`), `safety_score` | Unit tests for IRC math, wet/dry deltas, degenerate `R` (`None`/`0`/`<=0`/`inf`), SSD round-trip accuracy, fallback boundary (`0.44`/`0.45`/`0.46`), risk classification & summary scoring | DONE (32/32 passed) |
| 2 | `engine/cv_detector.py` (Part A) | OpenCV metrics: Mean Luminance & Contrast, Headlight Glare Bloom Ratio (road ROI), Blur/Fog/Rain Haze (Laplacian variance + dark-channel proxy). Outputs `visibility_score` (0–100), `condition` (`day\|night_clear\|night_glare\|rain_low_vis`), `cv_confidence` (0–1), fuses `is_wet_or_low_vis` | Unit tests on deterministic synthetic BGR frames (day, night clear, night glare, rain/haze, black/corrupt frame), confidence bounds, `is_wet_or_low_vis` override/fusion | DONE (42/42 cumulative passed) |
| 3 | `engine/cv_detector.py` (Part B) | Lazy-loaded YOLOv8n wrapper (2–3 FPS sampling, pluggable detector interface), class mapping (pedestrian, two-wheeler, cattle/animal, heavy vehicle, signs), shoulder proximity tagging, `no_sign_warning` on junctions/curves without signs | Unit tests with mock YOLO outputs (class filter, proximity tags, sign-occlusion trigger); integration test with real `yolov8n.pt` inference | DONE (49/49 cumulative passed) |
| 4 | `engine/annotator.py` | Draw YOLO boxes, Actual/Posted/`V_safe` speed bar, Visibility gauge, `FALLBACK ACTIVE` & `SYNTHETIC GPS` pills, `SAFE/CAUTION/CRITICAL` banner; H.264 MP4 re-encode via `ffmpeg` (`yuv420p`, `+faststart`); `save_blackspot_snapshot()` to `storage/outputs/` returning `snapshot_url` | Unit tests for frame overlay delta & JPEG snapshot writer; integration test verifying H.264 codec (`ffprobe`), frame count preservation, and readable snapshot files in `storage/outputs/` | DONE (53/53 cumulative passed) |
| 5 | `engine/analyzer.py`, `engine/benchmarks.py`, `engine/cli.py` | `analyze_video(video_path, geo_timeline, output_dir, job_id, ...)` stitching Phases 1–4, passing 4 locked fields into telemetry JSON, saving critical snapshots, summary metrics; Day/Night/Rain benchmark generator for `/api/v1/benchmarks`; standalone CLI | End-to-end integration tests on 3 synthetic clips (Day Rural Curve, Night Glare, Monsoon Rain + `is_wet_or_low_vis=True` + `synthetic_gps_fallback=True`); schema, codec, snapshot URL, and benchmark validation | DONE (58/58 cumulative passed) |
| 6 | Integration Handoff | Verify callable signatures & JSON shapes for Vrinda (`services/pipeline.py`) & Tanishq (`geo/aggregator.py`); test real dashcam `.mp4` if supplied | Full test suite pass (`pytest backend/tests/engine`), contract diff check against 11-page JSON examples + 4-page Team Sync overrides | DONE (60/60 cumulative passed) |
| 7 | Frontend Sync & Real Video E2E | Align `benchmarks.py` + `cli.py` with Amishi's `BenchmarksDrawer.jsx` (`day_rural`/`night_glare`/`rain_low_vis`, `sign_recall_pct`, `vru_precision_pct`, `failure_mode`) and verify real 720p H.264 video (`heropgvid.mp4`) e2e with real `YOLOv8Detector` | Frontend-contract parity tests + real 720p 360-frame H.264 + JPEG snapshot integration test | DONE (62/62 cumulative passed) |

## Decisions Pending Approval
1. **Install missing packages**: Approve installing `ultralytics` and `pytest`?
2. **Sight-distance (`D_vis`) & braking friction (`μ`) constants**: Confirm `D_vis` mapping from `visibility_score` 0→100 (proposed: linear 20 m → 180 m), and $\mu$ (`0.35` dry / `0.25` wet).
3. **`V_safe` upper cap**: Cap `V_safe` at `posted_speed_kmh` (proposed) or allow `V_safe > posted_speed_kmh` on straight clear roads?
4. **Snapshot naming convention**: Proposed `backend/storage/outputs/{job_id}_bs_{index:02d}.jpg` (for explicit blackspot calls) and `{job_id}_frame_{t_sec:04d}.jpg` (for auto-captured critical frames), URL prefix `/static/outputs/`.
5. **Hazard multipliers**: Confirm default multipliers — pedestrian `0.75`, cattle/animal `0.65`, two-wheeler `0.85`, heavy vehicle `0.90`, `no_sign_warning` `0.85`, fallback safety factor `0.85` (floor `15.0 km/h`).
6. **Sample `.mp4` clips**: Use synthetic OpenCV-generated `.mp4` clips for automated CI tests (always deterministic), plus optional real Indian dashcam clip(s) if you have any local path?
