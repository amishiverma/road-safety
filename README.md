<p align="center">
  <img src="frontend/src/assets/img/logo.png" alt="SurakshaTrace Logo" width="84" />
</p>
<h1 align="center">SurakshaTrace</h1>
<p align="center"><strong>AI + IRC Physics Road Safety Auditing & DDHI Countermeasure Platform</strong><br/>IIT Madras (CoERS / RBG Labs) Road Safety Hackathon 2027 — Theme 1: Safer Speeds on Rural Roads & Highways</p>

---

## Hackathon Deliverables & Links

| Deliverable | Link |
| :--- | :--- |
| **Demo Video** | [Add Demo Video Link](https://drive.google.com/file/d/1jy9b-eZZw8YHTpB_6eLkG4ECW20twW6k/view?usp=drive_link) |
| **Pitch Deck** | [Add Pitch Deck Link](https://drive.google.com/file/d/1v8pxLNDkEVlMzBtGszW02N0SQcsqbL6D/view?usp=drive_link) |
| **Idea Submission (Card 01)** | [External Link](https://drive.google.com/file/d/1yyDYBJTy2sYnNgw2ber2Z4KqWYGvg-Iy/view?usp=drive_link) |
| **Live MVP** | [Add Live MVP Link](https://road-safety-pi.vercel.app) |

---

## Problem & Solution

Static posted speed limits (60–80 km/h) fail on Indian rural highways where blind curves, pedestrians on narrow shoulders, oncoming LED high-beam glare, and monsoon spray drastically reduce stopping sight distance.

**SurakshaTrace** fuses **YOLOv8n + OpenCV** visibility scoring with **IRC-73 / SSD physics** (`V_safe`) to convert standard dashcam `.mp4` clips into dynamic safe-speed audits and ₹-priced DDHI repair plans. When glare or rain drops `cv_confidence < 0.45`, a confidence-gated **Honest Fallback** suppresses visual guesses and anchors `V_safe` purely to deterministic OSM curve geometry and wet-road friction—while **Synthetic GPS** interpolates coordinates along OSM corridors for GPS-less clips.

---

## Key Capabilities

- **Scroll-Scrubbed Dashcam Hero & Speed Dial HUD**: Sticky `<canvas>` sequence (`200` frames) driven by Framer Motion and an animated 220° automotive speedometer synced across 4 story acts.
- **`01 Audit Setup`**: Instant presets (Satara 70mai real feed, Night Glare, Monsoon Rain) plus custom `.mp4`/URL upload, optional `.csv`/`.gpx` logs, and Synthetic OSM corridor selection.
- **`02 Telemetry Studio`**: HTML5 video or YouTube IFrame player bidirectionally synced with Recharts (`Actual` vs `V_safe` vs `Posted`), radial safety gauge, Honest Fallback / Synthetic GPS alerts, and clickable incident log.
- **`03 Authority Map & BoQ`**: Satellite/Street/OSM Leaflet map with white-cased risk polylines, blackspot pins with frame snapshots, ₹ INR countermeasure BoQ, Model Honesty Benchmarks drawer, JSON export, and print-ready DRSC PDF.

---

## Repository Structure & Tech Stack

```text
road-safety/
├── backend/         # FastAPI API, SQLite DB, OSM/GPS matcher, YOLOv8n + IRC/SSD engine & tests
│   ├── app/         # main.py, database.py, schemas.py, engine/, geo/, routes/, services/
│   ├── storage/     # outputs/, uploads/, presets/ (SQLite + pre-computed corridors)
│   └── tests/       # Engine (Phases 0–7) + API / pipeline / E2E test suites
├── frontend/        # React 19 + Vite 8 + Tailwind v4 spatial glassmorphic UI
│   ├── public/      # favicon.png & 200 hero-frames/
│   └── src/         # api/, components/, config/, mocks/, pages/, assets/, utils/
├── docs/            # Card 01 Idea Submission HTML & Python PDF exporter
├── project_board.md
└── README.md
```

- **Frontend**: React 19 · Vite 8 · Tailwind CSS v4 · Framer Motion · Recharts · Leaflet (`react-leaflet`)
- **Backend**: Python · FastAPI · Uvicorn · SQLite · Pydantic v2 · `python-multipart`
- **CV & Physics**: Ultralytics YOLOv8n · OpenCV · NumPy · IRC-73 / IRC-38 / SSD formulas
- **Maps & Geo**: Esri World Imagery / Street + OpenStreetMap · 3-point Menger curvature · Dual-mode GPS

<details>
<summary><strong>REST API Contract (9 Frozen Endpoints)</strong></summary>

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/v1/presets` | List pre-computed highway corridor presets |
| `GET` | `/api/v1/geo/corridors` | List OSM corridors for synthetic GPS mode |
| `POST` | `/api/v1/audits/upload` | Queue dashcam `.mp4` (+ optional `.csv/.gpx`, `is_wet_or_low_vis`) |
| `GET` | `/api/v1/audits/{job_id}/status` | Poll processing status & progress |
| `GET` | `/api/v1/audits/{job_id}/telemetry` | Timeline, summary KPIs, `gps_source`, fallback & wet flags |
| `GET` | `/api/v1/audits/{job_id}/map` | Risk-coded polyline segments & blackspots (`snapshot_url`) |
| `GET` | `/api/v1/audits/{job_id}/interventions` | DDHI countermeasure BoQ & total INR estimate |
| `GET` | `/api/v1/benchmarks` | Day / Night / Rain recall, precision & fallback metrics |
| `GET` | `/api/v1/audits/{job_id}/export` | Consolidated JSON audit bundle download |

</details>

---

## Quickstart

### Frontend

```bash
cd frontend
npm install
npm run dev        # Runs on http://localhost:5173
```

To connect to the live FastAPI backend instead of mock data, create `frontend/.env`:

```env
VITE_USE_MOCK=false
VITE_API_URL=http://localhost:8000
```

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt -r requirements-engine.txt
uvicorn app.main:app --reload --port 8000
```

Verify builds & tests: `npm --prefix frontend run lint && npm --prefix frontend run build` · `pytest backend/tests`

---

## Team

| Member | Ownership |
| :--- | :--- |
| **Amishi Verma** | Frontend & Spatial UI (`frontend/` — Hero, 3-view dashboard, maps, print DRSC brief) |
| **Yash** | CV + IRC/SSD Physics Engine (`backend/app/engine/` — YOLOv8n, OpenCV visibility, Honest Fallback) |
| **Tanishq Parab** | Geo Matching & Aggregation (`backend/app/geo/` — OSMnx, Menger radius, blackspot clustering) |
| **Vrinda Panchal** | Backend API & Pipeline (`backend/app/main.py`, `routes/`, `services/`, `database.py`) |
