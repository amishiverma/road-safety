# SurakshaTrace

**AI + Physics Road Safety Auditing & Dynamic Safe Speed ($V_{safe}$) Platform**  
*IIT Madras (CoERS / RBG Labs) Road Safety Hackathon 2027 — Theme 1: Safer Speeds on Rural Roads and Highways*

![Frontend](https://img.shields.io/badge/Frontend-React%2019%20%2B%20Vite%208%20%2B%20Tailwind%20v4-D95D39?style=flat-square)
![Motion](https://img.shields.io/badge/Motion-Framer%20Motion%20%2B%20Canvas-18181B?style=flat-square)
![Engine](https://img.shields.io/badge/Engine-Python%203.12%20%2B%20YOLOv8n%20%2B%20OpenCV-15803D?style=flat-square)
![Standards](https://img.shields.io/badge/Standards-IRC--73%20%7C%20IRC--38%20%7C%20SSD-B45309?style=flat-square)
![Tests](https://img.shields.io/badge/Engine%20Tests-60%2F60%20Passing-15803D?style=flat-square)

---

## Executive Summary

Static posted speed limits fail on Indian rural highways and ghat corridors: **60 km/h feels safe in clear daylight, until a blind horizontal curve, oncoming LED high-beam glare, or monsoon spray cuts stopping sight distance in half.**

**SurakshaTrace** transforms standard dashcam `.mp4` footage (with optional `.csv`/`.gpx` GNSS logs) into:
1. Second-by-second **Dynamic Safe Speed ($V_{safe}$)** telemetry grounded in IRC road geometry and live environmental visibility.
2. Evidence-backed blackspot clusters with JPEG frame snapshots and **DDHI (Data-Driven Hyperlocal Interventions)** bills of quantities priced in **INR (`₹`)**.
3. A print-ready **District Road Safety Committee (DRSC)** executive brief.

---

## Core Technical Pillars

| Pillar | What It Does | Implementation Details |
|---|---|---|
| **CV & Visibility Scoring** | Detects VRU/road hazards & quantifies sight degradation | Lazy-loaded `YOLOv8n` (2–3 FPS sampling, shoulder proximity tagging, `no_sign_warning`) paired with OpenCV luminance, contrast, headlight glare bloom, and blur/fog/rain metrics (`visibility_score` 0–100, `condition`, `cv_confidence`). |
| **IRC-73 / IRC-38 & SSD Physics** | Computes deterministic dynamic safe speed ($V_{safe}$) | Horizontal curve formula $V = 3.6\sqrt{gR(e+f)}$ ($e = 0.07$, $f = 0.15$ dry / $0.10$ wet under `is_wet_or_low_vis`), exact Stopping Sight Distance solver ($t_r = 2.5\text{ s}$), and VRU/cattle/unmarked-junction multipliers. |
| **Honest Graceful Fallback** | Prevents AI hallucinations in adverse conditions | When glare or rain drives `cv_confidence < 0.45`, SurakshaTrace explicitly flags **`Honest Fallback Active`** and anchors $V_{safe}$ purely on conservative road geometry & wet-road friction. |
| **Dual-Mode GPS** | Works with or without dashcam GNSS telemetry | Uses real `.csv`/`.gpx` GPS tracks when supplied (`gps_source: "real"`), or falls back to **`synthetic_gps_fallback`** (`gps_source: "interpolated"`) along a selected OSM highway corridor. |
| **DDHI Countermeasure BoQ** | Converts hazards into funded engineering fixes | Clusters critical intervals with saved JPEG evidence (`snapshot_url`), classifies severity (`SAFE` / `CAUTION` / `CRITICAL`), and outputs prioritized MoRTH/IRC interventions with `₹` INR cost estimates. |

---

## Frontend Experience

Built with **React 19, Vite 8, Tailwind CSS v4, Framer Motion, Recharts, and Leaflet / react-leaflet**, featuring a single-file editable brand (`frontend/src/config/brand.js`), **Day/Night glassmorphic theming** backed by local road photography (`frontend/src/assets/img/light.jpeg` & `dark.jpeg`), and zero-API-key **Satellite Hybrid / Street / OSM** basemaps.

- **Scroll-Scrubbed Landing Hero (`LandingPage.jsx`)**: Apple-style sticky `480vh` `<canvas>` frame-sequence scrub (`200` frames at `1280×720` with DPR scaling, smooth Framer Motion `useSpring`, and feathered vignette) walking judges through 4 acts: *Static Speed Signs Lie → Night Glare & Monsoon Rain → AI Vision Meets IRC Physics → Every Blackspot Mapped & Priced*.
- **01 Audit Setup (`AuditLauncher.jsx`)**: Full-bleed Satellite/Street/OSM corridor map with an overlapping frosted inspector card (3-tile preset collage, distance/duration/GPS summary, safety score, CTA), condition filter pills, and a slide-over dashcam upload sheet (`.mp4`, optional `.csv`/`.gpx`, `is_wet_or_low_vis`, synthetic GPS speed slider, 1.5s status polling).
- **02 Telemetry Studio (`AnalyzerView.jsx`)**: Compact above-the-fold workstation with 3-clip quick switcher (*NH-48 Day Ghat*, *ECR Night Glare*, *NH-44 Monsoon Rain*), video/replay stage bidirectionally synced to a Recharts `AreaChart` (`Actual` vs `V_safe` vs `Posted`), radial Safety Score ring, contextual `Honest Fallback` / `Synthetic GPS` alerts, and clickable incident log.
- **03 Authority Map & BoQ (`AuthorityMapView.jsx`)**: Split risk-coded Leaflet map (white-cased polylines + clickable `<CircleMarker>` blackspots with snapshot popups) and right-side DDHI inspector, stacked INR countermeasure BoQ cards, total budget footer, slide-over **Model Honesty Benchmarks** drawer, 1-click JSON export, and clean light `@media print` DRSC PDF report.
- **Mock-First Toggle**: Controlled via `VITE_USE_MOCK` in `frontend/src/api/client.js` (defaults to realistic Indian highway mock data until the FastAPI backend is mounted).

> **Tip:** Glass translucency and road-veil opacity for both Light and Dark themes are centralized at the top of `frontend/src/index.css` (`--road-veil-opacity`, `--glass-card-alpha`, `--glass-blur`).

---

## Repository Architecture

```text
road-safety/
├── backend/
│   ├── app/engine/                    # Pure Python CV + Physics engine (zero FastAPI/DB imports)
│   │   ├── contracts.py               # Normalized dataclasses & 4 locked contract fields
│   │   ├── safe_speed.py              # IRC curve speed, SSD solver, fallback cap, risk scoring
│   │   ├── cv_detector.py             # OpenCV visibility/glare metrics + lazy YOLOv8n detector
│   │   ├── annotator.py               # Frame overlays, H.264 ffmpeg encode, JPEG snapshots
│   │   ├── analyzer.py                # End-to-end analyze_video() orchestrator
│   │   ├── benchmarks.py              # Day / Night / Rain honesty benchmark generator
│   │   └── cli.py                     # Standalone CLI runner (--video, --geo, --benchmarks)
│   ├── tests/engine/                  # 8 pytest suites (Phases 0–6, 60/60 passing)
│   └── requirements-engine.txt        # opencv-python, numpy, ultralytics, pytest
├── frontend/
│   ├── public/hero-frames/            # 200 extracted frames for scroll-scrubbed hero
│   ├── src/
│   │   ├── api/client.js              # Frozen 9-endpoint Axios client + VITE_USE_MOCK toggle
│   │   ├── assets/img/                # light.jpeg & dark.jpeg full-screen dashboard backdrops
│   │   ├── assets/vid/                # Source hero clip (heropgvid.mp4)
│   │   ├── components/                # Navbar, MapBasemap, MapHelpers, StatusPill, BenchmarksDrawer
│   │   ├── config/                    # brand.js, backgrounds.js, heroFrames.js
│   │   ├── mocks/mockData.js          # Realistic Indian highway mock audits & BoQ bundles
│   │   ├── pages/                     # LandingPage, AuditLauncher, AnalyzerView, AuthorityMapView
│   │   ├── utils/formatters.js        # INR formatting, mm:ss time, Title Case labels, risk colors
│   │   ├── App.jsx
│   │   ├── index.css                  # Tailwind v4 + CSS translucency vars + print stylesheet
│   │   └── main.jsx                   # Leaflet CSS + React root mount
│   ├── package.json
│   └── vite.config.js
├── project_board.md                   # CV + Physics engine phase tracker & locked contract notes
└── README.md
```

---

## REST API Contract (9 Frozen Endpoints)

| # | Method | Endpoint | Purpose | Current Status |
|---|---|---|---|---|
| 1 | `GET` | `/api/v1/presets` | List 3 pre-computed highway corridor presets | Mocked in `frontend/src/mocks/mockData.js` |
| 2 | `GET` | `/api/v1/geo/corridors` | List OSM highway corridors for synthetic GPS mode | Mocked in `frontend/src/mocks/mockData.js` |
| 3 | `POST` | `/api/v1/audits/upload` | Upload `.mp4`, optional `.csv/.gpx`, `corridor_id`, `assumed_speed_kmh`, `is_wet_or_low_vis` (`202`) | Mocked (simulated job queue) |
| 4 | `GET` | `/api/v1/audits/{job_id}/status` | Poll job status (`queued`/`processing`/`completed`/`failed`) & progress | Mocked (stepped polling) |
| 5 | `GET` | `/api/v1/audits/{job_id}/telemetry` | Timeline telemetry, summary metrics, `gps_source`, `synthetic_gps_fallback`, `is_wet_or_low_vis` | Engine implemented (`analyzer.py`); API mocked |
| 6 | `GET` | `/api/v1/audits/{job_id}/map` | Risk-colored polyline segments & blackspot clusters with `snapshot_url` | Snapshots implemented (`annotator.py`); API mocked |
| 7 | `GET` | `/api/v1/audits/{job_id}/interventions` | DDHI countermeasure BoQ items & `total_estimated_cost_inr` | Mocked in `frontend/src/mocks/mockData.js` |
| 8 | `GET` | `/api/v1/benchmarks` | Day / Night / Rain recall, precision, avg CV confidence, fallback rate, failure modes | Engine implemented (`benchmarks.py`); API mocked |
| 9 | `GET` | `/api/v1/audits/{job_id}/export` | Consolidated JSON audit bundle for archival & reporting | Mocked in `frontend/src/mocks/mockData.js` |

**Locked Contract Fields:** `gps_source` (`"real"` \| `"interpolated"`), `synthetic_gps_fallback` (`bool`), `snapshot_url` (`str` under `/static/outputs/...`), and `is_wet_or_low_vis` (`bool`).

---

## Local Setup & Quickstart

### Frontend (runs immediately in Mock-First mode)

```bash
cd frontend
npm install
npm run dev
```

Verify lint and production build:

```bash
npm run lint
npm run build
```

To connect the frontend to a live FastAPI server instead of mock data, create `frontend/.env`:

```env
VITE_USE_MOCK=false
VITE_API_URL=http://localhost:8000
```

### Backend Engine (CV + IRC/SSD Physics — standalone)

Only the pure-Python `backend/app/engine/` module and its test suite are currently committed in this repository (FastAPI server entrypoint is pending integration).

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements-engine.txt
pytest tests/engine
```

Run the standalone engine CLI (from `backend/`):

```bash
# Print Day / Night / Rain honesty benchmarks JSON
python -m app.engine.cli --benchmarks

# Analyze a dashcam clip + geo_timeline JSON
python -m app.engine.cli \
  --video path/to/dashcam.mp4 \
  --geo path/to/geo_timeline.json \
  --output-dir storage/outputs \
  --job-id demo_01
```

Optional CLI flags: `--wet`, `--synthetic-gps`, `--no-video`, `--telemetry-out path/to/out.json`. Note: H.264 MP4 encoding uses `ffmpeg` if installed on `PATH`.

---

## Team Ownership

| Workstream | Directory / Module | Scope | Status |
|---|---|---|---|
| **Frontend & Spatial UI** | `frontend/` | Scroll-scrubbed landing hero, 3-view dashboard, Leaflet Satellite/Street/OSM maps, Day/Night glass UI, print DRSC PDF, mock-first 9-endpoint client | Ready |
| **CV + Physics Engine** (Yash) | `backend/app/engine/`, `backend/tests/engine/` | YOLOv8n + OpenCV visibility scoring, IRC-73/SSD $V_{safe}$, honest fallback, H.264 annotation, JPEG snapshots, benchmarks CLI (60/60 tests) | Ready |
| **Backend API & Pipeline** (Vrinda) | `backend/app/services/pipeline.py`, FastAPI routes *(pending commit)* | Upload/status orchestration, SQLite persistence, static output serving (`/static/outputs/...`), 9 REST endpoints | In integration |
| **Geo Matching & Aggregation** (Tanishq) | `backend/app/geo/aggregator.py` *(pending commit)* | Bearing-aware `.csv`/`.gpx` map matching, OSM curve radius $R$ extraction (Menger curvature), synthetic corridor interpolation, blackspot clustering & BoQ | In integration |
