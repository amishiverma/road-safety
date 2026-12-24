# road-safety

THEME 1: DYNAMIC SAFE OPERATING SPEED & RURAL CORRIDOR SAFETY AUDITOR
vega-audit — Updated Implementation Plan
Unified Web2 MVP  |  4-Person Zero-Conflict Architecture  |  Frozen 9-Endpoint REST Contract
 

1. The Single Simple MVP Concept (3 Views, 1 Pipeline)
Instead of building separate tools, the team builds one unified Web2 application:
• View 1 — Audit Launcher: Upload a dashcam .mp4 (+ optional GPS .csv/.gpx or pick a real Indian highway corridor on the map) OR click one of 3 pre-loaded Indian road presets (Day Rural Curve, Night Highway Glare, Monsoon Rain Stretch) for instant demoing.
• View 2 — Live Driver & CV Analyzer: Plays the annotated dashcam video synced with an interactive Speed Profile Graph (Actual Speed vs. Static Posted Limit vs. Physics+AI Dynamic Safe Speed V_safe), live visibility/hazard badges, and an Honest Confidence/Fallback indicator (explicitly showing when glare/rain degrades CV and falls back to road geometry, plus when synthetic GPS interpolation is active).
• View 3 — DDHI Authority Blackspot Map & Fixes: Interactive map of flagged red-zones along the corridor, auto-recommended low-cost interventions (chevron boards, solar studs, rumble strips) with ₹ budget estimates, failure-mode benchmark table, and 1-click report export.
2. Zero-Conflict Repo Structure & Stack
• Frontend: React (Vite) + Tailwind CSS + react-leaflet + recharts + lucide-react
• Backend: Python 3.11 + FastAPI + SQLite + OpenCV + Ultralytics YOLOv8n + osmnx (OpenStreetMap)
vega-audit/
├── frontend/                   <-- AMISHI ONLY (React + Tailwind)
│   └── src/
│       ├── mocks/              (Mock JSON matching API contract for Day-1 UI dev)
│       ├── api/client.js       (Axios/fetch wrappers for all endpoints)
│       ├── pages/              (AuditLauncher, AnalyzerView, AuthorityMapView)
│       └── components/         (VideoPlayer, SpeedChart, CorridorMap, HazardTable)
│
├── backend/
│   ├── app/
│   │   ├── main.py             <-- VRINDA (FastAPI app, CORS, static mount, router wiring)
│   │   ├── schemas.py          <-- FROZEN CONTRACT (Everyone reads, Vrinda maintains)
│   │   ├── database.py         <-- VRINDA (SQLite jobs & blackspots tables)
│   │   ├── routes/
│   │   │   ├── audits.py       <-- VRINDA (Upload, presets, status, telemetry, report endpoints)
│   │   │   └── geo.py          <-- TANISHQ (Corridor search & GET /api/v1/audits/{job_id}/map)
│   │   ├── services/
│   │   │   ├── pipeline.py     <-- VRINDA (Orchestrates Tanishq + Yash; saves blackspot snapshots)
│   │   │   └── interventions.py<-- VRINDA (Low-cost ₹ fix rules & cost calculator)
│   │   ├── engine/             <-- YASH ONLY (Pure Python CV + Physics, no FastAPI code)
│   │   │   ├── cv_detector.py  (YOLOv8n signs/VRUs + glare/dark/rain metrics)
│   │   │   ├── safe_speed.py   (IRC curvature + sight-distance + friction math + fallback)
│   │   │   └── annotator.py    (Renders HUD + boxes onto output MP4)
│   │   └── geo/                <-- TANISHQ ONLY (OSM + GPS + Clustering)
│   │       ├── osm_fetcher.py  (OSM geometry, deterministic cache keys, curvature smoothing)
│   │       ├── gps_matcher.py  (GPX/CSV parser, bearing-aware snapping, interpolation fallback)
│   │       └── aggregator.py   (Clusters frame-level risks into map blackspot zones)
│   └── storage/
│       ├── presets/            <-- TANISHQ (Pre-clipped Indian Day/Night/Rain videos + thumbnails + JSON)
│       ├── uploads/
│       └── outputs/            (Annotated MP4s + extracted blackspot lat/lon snapshot JPEGs)
 
3. Exact 4-Person Division & Functionalities
1. Amishi — Frontend & UX Only (frontend/)
Builds against mocks/ from Hour 1, then flips a single USE_MOCK=false env flag to connect to FastAPI:
• Global Navigation & Theme: Clean dark/light engineering dashboard header with active audit selector, overall Corridor Safety Score badge, and quick toggle between the 3 views.
• Audit Launcher (Upload / Presets): 3 clickable Preset Corridor Cards (Day Rural Curve, Night Glare Highway, Rain/Fog Stretch) showing metadata, pre-generated thumbnails, and a short data-source badge noting whether the clip uses Real GPS or GPS-Interpolated coordinates (for verifiable demos).
• Upload & Map Picker: Drag-and-drop Video (.mp4) + optional GPS (.csv/.gpx) uploader, plus a Map Corridor Picker (select start/end points on a map to attach a real highway trace when no GPS file is provided), paired with a live processing progress stepper polling /status.
• Live Driver & CV Analyzer: Synced HTML5 Video Player (programmatic seek via videoRef.current.currentTime = t); live Telemetry HUD Cards (Actual Speed, Posted Speed, Dynamic Safe Speed V_safe, Visibility Score 0–100, Weather/Light Mode, FALLBACK ACTIVE warning pill, and SYNTHETIC GPS pill whenever synthetic_gps_fallback is true); interactive Recharts multi-line speed chart with red danger shading; and clickable Frame Hazard Feed.
• DDHI Authority Map & Report: Interactive Leaflet map with risk-colored route polyline and clickable blackspot pins displaying saved frame snapshot thumbnails, speed excess, and recommended fix; filterable Interventions & Cost Planner table (unit cost ₹, total corridor budget, expected risk reduction); and Model Honesty & Export Drawer (Day vs. Night vs. Rain benchmark table + JSON/Print PDF export).
2. Yash — Complex Logical Backend (backend/app/engine/)
Writes pure Python functions taking (video_path, geo_timeline) and returning structured JSON + annotated .mp4 (zero web/database code):
• Contract Alignment (analyze_video): Consumes Tanishq's standardized geo_timeline fields — curve_radius_m, posted_speed_kmh, is_wet_or_low_vis hints, and synthetic_gps_fallback — and passes synthetic_gps_fallback cleanly through to output telemetry JSON.
• Road Hazard & VRU Detection (cv_detector.py): Runs lightweight YOLOv8n every N frames (2–3 FPS) to detect pedestrians, two-wheelers, cattle/animals, heavy vehicles, and traffic/speed signs; flags approaching junctions/curves where no warning/speed sign was detected.
• Visibility, Night-Glare & Rain Estimator (cv_detector.py): Computes Mean Luminance & Contrast, Headlight Glare Bloom Ratio, and Blur/Fog/Rain Haze Score (Laplacian variance + dark-channel proxy). Outputs visibility_score (0–100), condition (day | night_clear | night_glare | rain_low_vis), and cv_confidence (0.0–1.0).
• Physics-Based Safe Operating Speed Engine (safe_speed.py): Computes Curve Safe Speed (V = 3.6 × sqrt(g × R × (e + f)), e=0.07, f=0.15 dry / 0.10 wet) using smoothed OSM radius R; solves Sight-Distance Safe Speed (D_vis = v × t_r + v² / (2gμ), t_r=2.5 s); applies friction multipliers for VRUs/cattle/unmarked junctions; and enforces fallback_active = True when cv_confidence < 0.45.
• HUD Video Annotator (annotator.py) & Benchmarks: Draws YOLO boxes, live speed bar, visibility gauge, and SAFE/CAUTION/CRITICAL banner onto H.264 .mp4, plus produces Day/Night/Rain benchmark precision and failure-mode metrics for the Honesty Drawer.
3. Tanishq — Geospatial, OSM & Data Pipeline (backend/app/geo/ + routes/geo.py)
Owns everything map, GPS, OpenStreetMap, and demo-dataset related:
• OSM Road Geometry & Speed Fetcher (osm_fetcher.py): Queries OpenStreetMap via osmnx / Overpass API using a deterministic corridor_id hash key and pre-baked fallback JSON cache for 3–5 real Indian stretches (e.g., NH-16 rural Odisha, NH-48 / Mumbai–Pune rural segments) so live demos never fail offline. Extracts highway class, maxspeed (or IRC default), and intersections/crossings.
• Menger Curvature Noise Guard: Smooths and resamples polyline nodes before computing 3-point Menger curvature radius R (and clamps degenerate collinear/duplicate GPS points) so GPS jitter never creates fake hairpin bends.
• GPS-to-Frame Synchronizer (gps_matcher.py): Parses uploaded .csv or .gpx files (timestamp, lat, lon, speed_kmh). Uses heading/bearing-aware snapping alongside distance so vehicles on divided or one-way highways don't snap to the opposite carriageway. In fallback mode (no GPS file), pulls the real OSM path between map-selected start/end points, interpolates realistic timestamps & speeds, and sets synthetic_gps_fallback = True.
• Blackspot Aggregator (aggregator.py): Merges Yash's per-second output (adjacent risky frames within ~100m where actual_speed > v_safe + 10) into clean Blackspot Clusters (id, lat, lon, start_sec, end_sec, peak_excess_kmh, primary_cause, severity).
• Preset Curation (storage/presets/) & Geo Routes (routes/geo.py): Prepares 3 real Indian dashcam clips (Day Rural, Night Glare, Rain) with matching OSM corridor data, pre-generated thumbnails, a gps_source flag (real vs. interpolated), and pre-computed outputs for <100ms loading. Serves GET /api/v1/geo/corridors and GET /api/v1/audits/{job_id}/map.
4. Vrinda — Core API, Orchestrator, DB & Interventions (backend/app/ + routes/audits.py)
Owns the FastAPI spine, database, async job runner, intervention rules, and API contract:
• Frozen Schema Contract (schemas.py) & SQLite (database.py): Defines exact Pydantic models (including synthetic_gps_fallback, gps_source, snapshot_url, and is_wet_or_low_vis) and stores audits and blackspots tables.
• Async Pipeline Orchestrator (services/pipeline.py): Receives upload → spawns FastAPI BackgroundTask → updates progress (10% Tanishq GPS/OSM → 40% Yash CV/Physics → 80% Yash Video Render → 90% Tanishq Clustering + Vrinda Interventions → 100% Done). Saves per-frame lat/lon JPEG snapshots into storage/outputs/ for each blackspot pin and wraps errors cleanly.
• Router Wiring (main.py): Mounts both routes/audits.py (Vrinda) and routes/geo.py (Tanishq), keeping GET /api/v1/audits/{job_id}/map cleanly under Tanishq's geo.py.
• Low-Cost DDHI Intervention & Cost Engine (services/interventions.py): Rule-based mapping from blackspot cause → low-cost IRC/MoRTH fix in ₹ (Chevron Boards + Transverse Bar Markings ₹18,000; Solar Road Studs + Blinkers ₹24,000; Pedestrian Crossing + 40 km/h Signage + Rumble Strips ₹15,000; High-Intensity Speed Limit Signboard ₹6,500).
• Audit & Report Endpoints (routes/audits.py): Serves presets, uploads, job status, full telemetry timeline, benchmark metrics, and downloadable JSON report.
4. Updated 9-Endpoint REST API Contract (Frozen at Hour 0)
Endpoint
Owner
Purpose & Key Contract Fields
GET /api/v1/presets
Vrinda
Preset cards with thumbnail_url and gps_source ('real' | 'interpolated').
GET /api/v1/geo/corridors
Tanishq
Deterministically hashed cached Indian corridors with polyline coordinates.
POST /api/v1/audits/upload
Vrinda
Multipart upload (title, video, optional gps_file / corridor_id / assumed_speed_kmh). Returns 202 + job_id.
GET /api/v1/audits/{job_id}/status
Vrinda
Polled every 1.5s until status is 'completed' or 'failed'.
GET /api/v1/audits/{job_id}/telemetry
Vrinda + Yash
Summary & timeline including synthetic_gps_fallback, safe_speed_kmh, curve_radius_m, visibility_score, cv_confidence, fallback_active.
GET /api/v1/audits/{job_id}/map
Tanishq (geo.py)
Risk-colored route segments + blackspot pins, each including snapshot_url.
GET /api/v1/audits/{job_id}/interventions
Vrinda
Prescribed low-cost ₹ fixes, priorities, and expected risk reduction.
GET /api/v1/benchmarks
Yash / Vrinda
Day vs. Night Glare vs. Rain accuracy/failure metrics for Honesty Drawer.
GET /api/v1/audits/{job_id}/export
Vrinda
Consolidated JSON audit package for District Road Safety Committee submission.
 
5. Execution & Integration Rules (Zero Chaos)
Hour 0 Alignment (30 mins together)
Lock exact JSON shapes in backend/app/schemas.py (including synthetic_gps_fallback, gps_source, snapshot_url, and is_wet_or_low_vis), enable FastAPI CORSMiddleware (allow_origins=['*']), and initialize the repo folder structure.
 
• Amishi (Parallel): Builds all 3 React views immediately using src/mocks/, including Real/Interpolated GPS badges, SYNTHETIC GPS pill, and blackspot snapshot popups.
• Yash (Parallel): Tests engine/ standalone via CLI on one .mp4 + sample geo_timeline JSON containing curve_radius_m, posted_speed_kmh, is_wet_or_low_vis, and synthetic_gps_fallback.
• Tanishq (Parallel): Tests geo/ standalone on the 3–5 cached Indian stretches, verifies smoothed Menger curvature values, tests bearing-aware GPS snapping, and builds the 3 presets + thumbnails.
• Vrinda (Parallel): Builds FastAPI routes, SQLite, intervention rules, snapshot extraction, and pipeline.py (wiring in routes/geo.py) using dummy stubs first.
• Single Integration Checkpoint: Drop Tanishq's build_geo_timeline(...) and Yash's analyze_video(video_path, geo_timeline) into pipeline.py, pre-run the 3 presets, and flip Amishi's USE_MOCK=false.