<p align="center">
  <img src="frontend/src/assets/img/logo.png" alt="SurakshaTrace Logo" width="84" />
</p>
<h1 align="center">SurakshaTrace</h1>
<p align="center"><strong>AI + IRC Physics Road Safety Auditing & DDHI Countermeasure Platform</strong><br/>IIT Madras (CoERS / RBG Labs) Road Safety Hackathon 2027 — Theme 1: Safer Speeds on Rural Roads & Highways</p>

<p align="center">
  <img src="https://img.shields.io/badge/Frontend-React%2019%20%2B%20Vite%208%20%2B%20Tailwind%20v4-D95D39?style=flat-square" alt="Frontend" />
  <img src="https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLite%20%2B%20Python%203.12-18181B?style=flat-square" alt="Backend" />
  <img src="https://img.shields.io/badge/Engine-YOLOv8n%20%2B%20OpenCV-15803D?style=flat-square" alt="Engine" />
  <img src="https://img.shields.io/badge/Standards-IRC--73%20%7C%20IRC--38%20%7C%20SSD-B45309?style=flat-square" alt="Standards" />
</p>

---

## Executive Summary

Static posted speed limits fail on Indian rural highways and ghat corridors: **60 km/h feels safe in clear daylight, until a blind horizontal curve, oncoming LED high-beam glare, or monsoon spray cuts stopping sight distance in half.**

**SurakshaTrace** transforms standard dashcam `.mp4` footage (or YouTube dashcam links + optional `.csv`/`.gpx` GNSS logs) into:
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
| **Dual-Mode GPS & OSM Matching** | Works with or without dashcam GNSS telemetry | Bearing-aware `.csv`/`.gpx` map matching (`gps_matcher.py`, `osm_fetcher.py`), or **`synthetic_gps_fallback`** (`gps_source: "interpolated"`) along a selected OSM highway corridor. |
| **DDHI Countermeasure BoQ** | Converts hazards into funded engineering fixes | Clusters critical intervals with saved JPEG evidence (`snapshot_url`), classifies severity (`SAFE` / `CAUTION` / `CRITICAL`), and outputs prioritized MoRTH/IRC interventions with `₹` INR cost estimates (`interventions.py`). |

---

## Frontend Experience

Built with **React 19, Vite 8, Tailwind CSS v4, Framer Motion, Recharts, and Leaflet / react-leaflet**, featuring a single-file editable brand (`frontend/src/config/brand.js`), **Day/Night glassmorphic theming** backed by local road photography (`frontend/src/assets/img/light.jpeg` & `dark.jpeg`), and zero-API-key **Satellite Hybrid / Street / OSM** basemaps (`MapBasemap.jsx`).

- **Scroll-Scrubbed Landing Hero (`LandingPage.jsx` + `SpeedDialHud.jsx`)**: Sticky `480vh` DPR-sharp `<canvas>` frame-sequence scrub (`200` frames at `1280×720`, smooth Framer Motion `useSpring`, soft feathered vignette) paired with an animated **220° automotive Speed Dial HUD** interpolating speed (`54 → 74 → 48 → 35 km/h`), `V_safe 35` marker, and emerald → amber → crimson → emerald glow across 4 story acts.
- **01 Audit Setup (`AuditLauncher.jsx`)**: Full-bleed Satellite/Street/OSM corridor map (`MapBasemap.jsx`) with overlapping frosted inspector card (3-tile preset collage including live YouTube preview for *Satara Rural Village Corridor*, distance/duration/GPS summary, safety score, CTA), condition filter pills, and slide-over upload sheet supporting `.mp4`, optional `.csv`/`.gpx`, **YouTube / Video URL input**, `is_wet_or_low_vis`, synthetic GPS speed slider, and 1.5s status polling.
- **02 Telemetry Studio (`AnalyzerView.jsx` + `YouTubeSyncPlayer.jsx`)**: Compact above-the-fold workstation with 3-clip switcher (*Satara Rural (70mai)* backed by `https://www.youtube.com/watch?v=oLV3XBCI_sQ`, *ECR Night Glare*, *NH-44 Monsoon Rain*), auto-detected YouTube IFrame player / HTML5 `<video>` / replay stage bidirectionally synced to a Recharts `AreaChart` (`Actual` vs `V_safe` vs `Posted`), radial Safety Score ring, `Honest Fallback` / `Synthetic GPS` alerts, and clickable incident log.
- **03 Authority Map & BoQ (`AuthorityMapView.jsx`)**: Split risk-coded Leaflet map (white-cased polylines over satellite terrain + clickable `<CircleMarker>` blackspots with snapshot popups & `Inspect Frame at t=XXs` jump) and right-side DDHI inspector, stacked INR countermeasure BoQ cards, total budget footer, slide-over **Model Honesty Benchmarks** drawer (`BenchmarksDrawer.jsx`), 1-click JSON export, and clean light `@media print` DRSC PDF report.
- **Mock-First Toggle**: Controlled via `VITE_USE_MOCK` in `frontend/src/api/client.js` (defaults to realistic Indian highway mock data including real Satara GPS coordinates when `VITE_USE_MOCK !== "false"`).

> **Tip:** Glass translucency and road-veil opacity for both Light and Dark themes are centralized at the top of `frontend/src/index.css` (`--road-veil-opacity`, `--glass-card-alpha`, `--glass-blur`).

---

## Repository Architecture

```text
road-safety/
├── backend/
│   ├── app/
│   │   ├── main.py                    # FastAPI entrypoint, CORS, /static mount, lifespan hydration
│   │   ├── database.py                # SQLite schema & audit/preset persistence
│   │   ├── schemas.py                 # Pydantic v2 request/response schemas
│   │   ├── engine/                    # Pure Python CV + Physics engine (zero FastAPI/DB imports)
│   │   │   ├── contracts.py           # Normalized dataclasses & 4 locked contract fields
│   │   │   ├── safe_speed.py          # IRC curve speed, SSD solver, fallback cap, risk scoring
│   │   │   ├── cv_detector.py         # OpenCV visibility/glare metrics + lazy YOLOv8n detector
│   │   │   ├── annotator.py           # Frame overlays, H.264 ffmpeg encode, JPEG snapshots
│   │   │   ├── analyzer.py            # End-to-end analyze_video() orchestrator
│   │   │   ├── benchmarks.py          # Day / Night / Rain honesty benchmark generator
│   │   │   └── cli.py                 # Standalone CLI runner (--video, --geo, --benchmarks)
│   │   ├── geo/                       # Geospatial matching & OSM geometry
│   │   │   ├── aggregator.py          # Segment & blackspot aggregation
│   │   │   ├── gps_matcher.py         # Bearing-aware .csv/.gpx GPS matching & synthetic fallback
│   │   │   └── osm_fetcher.py         # OSM corridor fetcher & cache
│   │   ├── routes/
│   │   │   ├── audits.py              # Upload, status, telemetry, map, interventions, benchmarks, export
│   │   │   └── geo.py                 # OSM corridor endpoints
│   │   └── services/
│   │       ├── interventions.py       # DDHI countermeasure BoQ & INR cost estimator
│   │       └── pipeline.py            # Background audit pipeline orchestration
│   ├── tests/
│   │   ├── engine/                    # Phases 0–7 CV + physics unit & integration tests
│   │   └── test_*.py                  # API, DB, pipeline, interventions & E2E integration tests
│   ├── requirements.txt               # FastAPI, uvicorn, pydantic, python-multipart, opencv, httpx, pytest
│   └── requirements-engine.txt        # opencv-python, numpy, ultralytics, pytest
├── frontend/
│   ├── public/
│   │   ├── favicon.png                # SurakshaTrace app icon
│   │   └── hero-frames/               # 200 extracted frames for scroll-scrubbed hero
│   ├── src/
│   │   ├── api/client.js              # Frozen 9-endpoint Axios client + VITE_USE_MOCK toggle
│   │   ├── assets/img/                # logo.png, light.jpeg, dark.jpeg
│   │   ├── assets/vid/                # Source hero clip (heropgvid.mp4)
│   │   ├── components/                # Navbar, SpeedDialHud, YouTubeSyncPlayer, MapBasemap,
│   │   │                              # MapHelpers, StatusPill, BenchmarksDrawer
│   │   ├── config/                    # brand.js, backgrounds.js, heroFrames.js
│   │   ├── mocks/mockData.js          # Real Satara 70mai GPS preset + Night/Rain mock audits
│   │   ├── pages/                     # LandingPage, AuditLauncher, AnalyzerView, AuthorityMapView
│   │   ├── utils/formatters.js        # INR formatting, mm:ss time, extractYouTubeId, labels, risk colors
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

| # | Method | Endpoint | Purpose | Backend Module |
|---|---|---|---|---|
| 1 | `GET` | `/api/v1/presets` | List pre-computed highway corridor presets | `app/routes/audits.py` |
| 2 | `GET` | `/api/v1/geo/corridors` | List OSM highway corridors for synthetic GPS mode | `app/routes/geo.py` |
| 3 | `POST` | `/api/v1/audits/upload` | Upload `.mp4`, optional `.csv/.gpx`, `corridor_id`, `assumed_speed_kmh`, `is_wet_or_low_vis` (`202`) | `app/routes/audits.py` |
| 4 | `GET` | `/api/v1/audits/{job_id}/status` | Poll job status (`queued`/`processing`/`completed`/`failed`) & progress | `app/routes/audits.py` |
| 5 | `GET` | `/api/v1/audits/{job_id}/telemetry` | Timeline telemetry, summary metrics, `gps_source`, `synthetic_gps_fallback`, `is_wet_or_low_vis` | `app/routes/audits.py` + `engine/analyzer.py` |
| 6 | `GET` | `/api/v1/audits/{job_id}/map` | Risk-colored polyline segments & blackspot clusters with `snapshot_url` | `app/routes/audits.py` + `geo/aggregator.py` |
| 7 | `GET` | `/api/v1/audits/{job_id}/interventions` | DDHI countermeasure BoQ items & `total_estimated_cost_inr` | `app/routes/audits.py` + `services/interventions.py` |
| 8 | `GET` | `/api/v1/benchmarks` | Day / Night / Rain recall, precision, avg CV confidence, fallback rate, failure modes | `app/routes/audits.py` + `engine/benchmarks.py` |
| 9 | `GET` | `/api/v1/audits/{job_id}/export` | Consolidated JSON audit bundle for archival & reporting | `app/routes/audits.py` |

Plus `GET /health` liveness check and `/static/outputs/...` served from `backend/storage/`.  
**Locked Contract Fields:** `gps_source` (`"real"` \| `"interpolated"`), `synthetic_gps_fallback` (`bool`), `snapshot_url` (`str`), and `is_wet_or_low_vis` (`bool`).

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

To connect the frontend to the live FastAPI server instead of mock data, create `frontend/.env`:

```env
VITE_USE_MOCK=false
VITE_API_URL=http://localhost:8000
```

### Backend (FastAPI + CV/Physics Engine)

```bash
cd backend
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install -r requirements-engine.txt
uvicorn app.main:app --reload --port 8000
```

Run tests:

```bash
# Full backend & API test suite
pytest

# CV + Physics engine tests only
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

Optional CLI flags: `--wet`, `--synthetic-gps`, `--no-video`, `--telemetry-out path/to/out.json`. Note: H.264 MP4 re-encoding uses `ffmpeg` if installed on `PATH`.

---

## Team Ownership

| Workstream | Directory / Module | Scope | Status |
|---|---|---|---|
| **Frontend & Spatial UI** | `frontend/` | Scroll-scrubbed landing hero, `SpeedDialHud`, `YouTubeSyncPlayer`, 3-view dashboard, Leaflet Satellite/Street/OSM maps, Day/Night glass UI, print DRSC PDF, mock-first 9-endpoint client | Ready |
| **CV + Physics Engine** (Yash) | `backend/app/engine/`, `backend/tests/engine/` | YOLOv8n + OpenCV visibility scoring, IRC-73/SSD $V_{safe}$, honest fallback, H.264 annotation, JPEG snapshots, benchmarks CLI | Ready |
| **Backend API & Pipeline** (Vrinda) | `backend/app/main.py`, `routes/audits.py`, `services/`, `database.py` | FastAPI server, upload/status orchestration, SQLite persistence, static output serving, DDHI BoQ service, 9 REST endpoints | Ready |
| **Geo Matching & Aggregation** (Tanishq) | `backend/app/geo/`, `routes/geo.py` | Bearing-aware `.csv`/`.gpx` map matching, OSM curve radius $R$ extraction, synthetic corridor interpolation, blackspot clustering | Ready |
