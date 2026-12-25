import { Fragment, useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FileVideo,
  Loader2,
  MapPin,
  Plus,
  Upload,
  X,
} from 'lucide-react'
import { CircleMarker, MapContainer, Polyline, Tooltip } from 'react-leaflet'
import {
  USE_MOCK,
  fetchAuditStatus,
  fetchAuditTelemetry,
  fetchCorridors,
  fetchPresets,
  uploadAudit,
} from '../api/client.js'
import { MapBasemapLayers, MapBasemapSwitcher } from '../components/MapBasemap.jsx'
import { FitBounds, SpatialZoomControls } from '../components/MapHelpers.jsx'
import { BRAND } from '../config/brand.js'
import { extractYouTubeId, formatTimeSec, getConditionMeta } from '../utils/formatters.js'

const PRESET_META = {
  preset_01_day_rural: {
    region: 'Odisha · NH-16 Rural Corridor',
    blurb: 'Pre-computed daylight rural highway segment with sharp curve speed excess and missing warning signage.',
  },
  preset_02_night_glare: {
    region: 'Maharashtra · NH-48 Mumbai–Pune',
    blurb: 'Night corridor impacted by oncoming LED high-beam glare triggering Honest Fallback on geometry + weather.',
  },
  preset_03_rain_low_vis: {
    region: 'Kerala · SH-1 Monsoon Corridor',
    blurb: 'Heavy monsoon rain and spray reducing stopping sight distance and wet pavement friction.',
  },
  preset_satara_rural: {
    region: 'MAHARASHTRA · KARAD–SATARA RURAL ROAD',
    blurb: 'Real 70mai dashcam feed off highway into village arch, blind tree-covered curve (R=65m), and undivided VRU conflict zones.',
  },
  'preset-ecr-night': {
    region: 'Tamil Nadu · East Coast Road',
    blurb: 'Coastal two-lane stretch impacted by oncoming high-beam glare and unlit pedestrian crossings.',
  },
  'preset-nh44-rain': {
    region: 'Tamil Nadu · NH-44 Bypass Corridor',
    blurb: 'Monsoon spray and wet pavement reduce stopping sight distance below posted operating limits.',
  },
}

const FILTER_TABS = [
  { condition: 'day_rural', label: 'Day Rural' },
  { condition: 'night_glare', label: 'Night Glare' },
  { condition: 'rain_low_vis', label: 'Monsoon Rain' },
]

export default function AuditLauncher({ onOpenAudit }) {
  const [presets, setPresets] = useState([])
  const [corridors, setCorridors] = useState([])
  const [activePresetIdx, setActivePresetIdx] = useState(0)
  const [basemap, setBasemap] = useState('satellite')
  const [previewTelemetry, setPreviewTelemetry] = useState(null)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [loadingInit, setLoadingInit] = useState(true)
  const [initError, setInitError] = useState(null)

  // Upload form
  const [title, setTitle] = useState('')
  const [videoFile, setVideoFile] = useState(null)
  const [videoUrlInput, setVideoUrlInput] = useState('')
  const [gpsFile, setGpsFile] = useState(null)
  const [corridorId, setCorridorId] = useState('')
  const [assumedSpeed, setAssumedSpeed] = useState(BRAND.defaultAssumedSpeed)
  const [isWetOrLowVis, setIsWetOrLowVis] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [jobState, setJobState] = useState(null)
  const [formError, setFormError] = useState(null)
  const pollTimerRef = useRef(null)

  useEffect(() => {
    let active = true
    async function load() {
      setLoadingInit(true)
      setInitError(null)
      try {
        const [presetList, corridorList] = await Promise.all([
          fetchPresets(),
          fetchCorridors(),
        ])
        if (!active) return
        setPresets(Array.isArray(presetList) ? presetList : [])
        const validCorridors = Array.isArray(corridorList) ? corridorList : []
        setCorridors(validCorridors)
        if (validCorridors.length > 0) setCorridorId(validCorridors[0].corridor_id)
      } catch (err) {
        if (active) setInitError(err?.message || 'Failed to load corridors')
      } finally {
        if (active) setLoadingInit(false)
      }
    }
    load()
    return () => {
      active = false
      if (pollTimerRef.current) clearInterval(pollTimerRef.current)
    }
  }, [])

  const activePreset = presets[activePresetIdx] || presets[0] || null
  const activeCorridor = corridors[activePresetIdx] || corridors[0] || null

  // Fetch preview summary telemetry for active preset so inspector & map callout show real geometry stats
  useEffect(() => {
    if (!activePreset?.job_id) return
    let active = true
    fetchAuditTelemetry(activePreset.job_id)
      .then((data) => {
        if (active) setPreviewTelemetry(data)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [activePreset?.job_id])

  const fitCoords = useMemo(() => {
    if (activeCorridor?.polyline?.length) return activeCorridor.polyline
    return corridors.flatMap((c) => c.polyline || [])
  }, [activeCorridor, corridors])

  const samplePoint = useMemo(() => {
    const tl = previewTelemetry?.timeline
    if (!tl || tl.length === 0) return null
    return tl[Math.floor(tl.length * 0.28)] || tl[0]
  }, [previewTelemetry])

  const activeMeta = activePreset
    ? PRESET_META[activePreset.job_id] || {
        region: 'National Highway Survey',
        blurb: 'Pre-computed road safety corridor audit with IRC-73 safe speed profile.',
      }
    : null

  const useSyntheticGps = !gpsFile

  function stopPolling() {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current)
      pollTimerRef.current = null
    }
  }

  async function handleSubmit(e) {
    e.preventDefault()
    setFormError(null)
    const trimmedUrl = videoUrlInput.trim()
    if (!USE_MOCK && !videoFile) {
      setFormError('Please select a dashcam .mp4 file before uploading to the live backend.')
      return
    }
    if (!videoFile && !trimmedUrl) {
      setFormError('Select a dashcam .mp4 file or paste a YouTube / video URL.')
      return
    }
    if (useSyntheticGps && !corridorId) {
      setFormError('Select an OSM corridor for synthetic GPS interpolation.')
      return
    }

    const fd = new FormData()
    fd.append(
      'title',
      title.trim() ||
        (videoFile ? videoFile.name.replace(/\.mp4$/i, '') : '') ||
        'Custom Highway Audit',
    )
    if (videoFile) fd.append('video', videoFile)
    if (trimmedUrl) fd.append('video_url', trimmedUrl)
    if (gpsFile) {
      fd.append('gps_file', gpsFile)
    } else {
      fd.append('corridor_id', corridorId)
      fd.append('assumed_speed_kmh', String(assumedSpeed))
    }
    fd.append('is_wet_or_low_vis', String(isWetOrLowVis))

    stopPolling()
    setSubmitting(true)
    try {
      const created = await uploadAudit(fd)
      setJobState({
        job_id: created.job_id,
        status: created.status || 'queued',
        progress: created.progress ?? 5,
        current_step: 'Job queued for CV & IRC-73/SSD processing...',
        error: null,
      })

      pollTimerRef.current = setInterval(async () => {
        try {
          const status = await fetchAuditStatus(created.job_id)
          setJobState(status)
          if (status.status === 'completed') {
            stopPolling()
            setSubmitting(false)
            setUploadOpen(false)
            setTimeout(() => onOpenAudit(created.job_id), 250)
          } else if (status.status === 'failed') {
            stopPolling()
            setSubmitting(false)
            setFormError(status.error || 'Audit processing failed.')
          }
        } catch (pollErr) {
          stopPolling()
          setSubmitting(false)
          setFormError(pollErr?.message || 'Lost connection while polling status.')
        }
      }, 1500)
    } catch (err) {
      setSubmitting(false)
      setFormError(err?.message || 'Upload failed. Check backend connectivity.')
    }
  }

  return (
    <div className="space-y-4">
      {initError && (
        <div className="flex items-center gap-2 rounded-2xl border border-[#DC2626]/30 bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C] dark:bg-[#DC2626]/10 dark:text-[#FCA5A5]">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{initError}</span>
        </div>
      )}

      {/* Full-Bleed Rounded Spatial Map Canvas */}
      <div
        className={`relative h-[calc(100vh-120px)] max-h-[640px] min-h-[500px] w-full overflow-hidden rounded-[26px] border border-white/60 shadow-[0_16px_42px_rgba(0,0,0,0.12)] dark:border-white/12 dark:shadow-[0_20px_50px_rgba(0,0,0,0.5)] map-mode-${basemap} ${
          basemap !== 'satellite' ? 'map-invertible' : ''
        }`}
      >
        <MapContainer
          center={[12.54, 78.2]}
          zoom={12}
          zoomControl={false}
          className="h-full w-full"
          scrollWheelZoom={true}
        >
          <MapBasemapLayers mode={basemap} />
          <FitBounds coords={fitCoords} padding={[80, 80]} />
          <SpatialZoomControls fitCoords={fitCoords} />

          {corridors.map((c, idx) => {
            const isSelected = idx === activePresetIdx
            return (
              <Fragment key={c.corridor_id}>
                {/* Outer casing for crisp readability over satellite terrain */}
                <Polyline
                  positions={c.polyline}
                  interactive={false}
                  pathOptions={{
                    color: basemap === 'satellite' ? '#FFFFFF' : '#09090B',
                    weight: isSelected ? 8 : 5.5,
                    opacity: isSelected ? 0.45 : 0.25,
                  }}
                />
                <Polyline
                  positions={c.polyline}
                  pathOptions={{
                    color: isSelected ? '#D95D39' : '#E4E4E7',
                    weight: isSelected ? 4.5 : 3,
                    opacity: isSelected ? 0.98 : 0.65,
                  }}
                  eventHandlers={{
                    click: () => setActivePresetIdx(idx),
                  }}
                >
                  <Tooltip sticky>{c.name}</Tooltip>
                </Polyline>
              </Fragment>
            )
          })}

          {activeCorridor && (
            <>
              <CircleMarker
                center={[activeCorridor.start_lat, activeCorridor.start_lon]}
                radius={7}
                pathOptions={{ color: '#FFFFFF', weight: 2.5, fillColor: '#15803D', fillOpacity: 1 }}
              >
                <Tooltip>Start Point</Tooltip>
              </CircleMarker>
              <CircleMarker
                center={[activeCorridor.end_lat, activeCorridor.end_lon]}
                radius={7}
                pathOptions={{ color: '#FFFFFF', weight: 2.5, fillColor: '#C92A2A', fillOpacity: 1 }}
              >
                <Tooltip>End Point</Tooltip>
              </CircleMarker>
            </>
          )}
        </MapContainer>

        {/* Floating Top Map Filter Pills */}
        <div className="pointer-events-none absolute inset-x-4 top-3.5 z-[460] flex flex-wrap items-center justify-end gap-2 lg:left-[368px]">
          <div className="pointer-events-auto flex flex-wrap items-center gap-1.5">
            {FILTER_TABS.map(({ condition, label }) => {
              const idx = presets.findIndex((p) => p.condition === condition)
              const active = idx === activePresetIdx && idx !== -1
              return (
                <button
                  key={condition}
                  type="button"
                  onClick={() => {
                    if (idx !== -1) setActivePresetIdx(idx)
                  }}
                  className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition ${
                    active
                      ? 'bg-[#18181B] text-white shadow-md dark:bg-[#F4F4F5] dark:text-[#18181B]'
                      : 'spatial-pill text-[#111315] hover:scale-[1.02] dark:text-[#F4F4F5]'
                  }`}
                >
                  {label}
                </button>
              )
            })}
            <button
              type="button"
              onClick={() => setUploadOpen(true)}
              className="inline-flex items-center gap-1 rounded-full bg-[#D95D39] px-3.5 py-1.5 text-xs font-semibold text-white shadow-md transition hover:bg-[#c24f2d]"
            >
              <Plus className="h-3.5 w-3.5" />
              Upload Dashcam
            </button>
          </div>
        </div>

        {/* Floating Glass Map Telemetry Callout */}
        {samplePoint && (
          <div className="spatial-pill pointer-events-none absolute right-4 top-16 z-[450] hidden rounded-2xl px-3.5 py-2.5 lg:block">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-[#6B6B70] dark:text-[#A1A1AA]">
              Critical Bend Preview
            </p>
            <div className="num-tab mt-1.5 flex items-center gap-4 text-xs">
              <div>
                <div className="text-[10px] text-[#6B6B70] dark:text-[#A1A1AA]">Curve R</div>
                <div className="font-bold text-[#161618] dark:text-[#F4F4F5]">
                  {samplePoint.curve_radius_m} m
                </div>
              </div>
              <div className="h-6 w-px bg-black/10 dark:bg-white/15" />
              <div>
                <div className="text-[10px] text-[#6B6B70] dark:text-[#A1A1AA]">Posted</div>
                <div className="font-bold text-[#161618] dark:text-[#F4F4F5]">
                  {samplePoint.posted_speed_kmh} km/h
                </div>
              </div>
              <div className="h-6 w-px bg-black/10 dark:bg-white/15" />
              <div>
                <div className="text-[10px] text-[#6B6B70] dark:text-[#A1A1AA]">V_safe</div>
                <div className="font-bold text-[#15803D] dark:text-[#4ADE80]">
                  {samplePoint.safe_speed_kmh} km/h
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Floating Basemap Switcher (Satellite | Street | OSM) */}
        <div className="pointer-events-none absolute left-4 top-16 z-[460] lg:bottom-5 lg:left-[368px] lg:top-auto">
          <MapBasemapSwitcher
            mode={basemap}
            onChange={setBasemap}
            className="pointer-events-auto"
          />
        </div>

        {/* Floating Left Inspector Card (3-tile bento collage + metadata + CTA) */}
        <aside className="spatial-card absolute inset-x-3 bottom-3 z-[470] flex max-h-[60%] flex-col overflow-y-auto rounded-3xl p-4 sm:w-[340px] lg:inset-y-3.5 lg:left-3.5 lg:right-auto lg:max-h-none">
          {loadingInit || !activePreset ? (
            <div className="space-y-3">
              <div className="h-36 animate-pulse rounded-2xl bg-black/5 dark:bg-white/10" />
              <div className="h-5 w-3/4 animate-pulse rounded bg-black/5 dark:bg-white/10" />
              <div className="h-14 animate-pulse rounded-2xl bg-black/5 dark:bg-white/10" />
            </div>
          ) : (
            <div className="flex flex-1 flex-col justify-between gap-3">
              <div className="space-y-3">
                {/* 3-Tile Bento Collage (1 tall + 2 stacked; real muted looping video for Satara) */}
                <div className="grid h-36 grid-cols-3 gap-2">
                  <button
                    type="button"
                    onClick={() => setActivePresetIdx(0)}
                    className={`col-span-2 overflow-hidden rounded-2xl border bg-[#14161B] transition ${
                      activePresetIdx === 0
                        ? 'border-[#D95D39] ring-2 ring-[#D95D39]/40'
                        : 'border-white/40 opacity-85 hover:opacity-100 dark:border-white/10'
                    }`}
                  >
                    {(() => {
                      const p0 = presets[0]
                      const ytId = extractYouTubeId(p0?.video_url)
                      if (ytId) {
                        return (
                          <img
                            src={`https://img.youtube.com/vi/${ytId}/hqdefault.jpg`}
                            alt={p0?.title || 'Preset 1'}
                            className="h-full w-full object-cover"
                          />
                        )
                      }
                      if (p0?.video_url) {
                        return (
                          <video
                            src={p0.video_url}
                            poster={p0.thumbnail_url}
                            autoPlay
                            muted
                            loop
                            playsInline
                            preload="metadata"
                            className="h-full w-full object-cover"
                          />
                        )
                      }
                      return (
                        <img
                          src={p0?.thumbnail_url}
                          alt={p0?.title || 'Preset 1'}
                          className="h-full w-full object-cover"
                        />
                      )
                    })()}
                  </button>
                  <div className="grid grid-rows-2 gap-2">
                    {[1, 2].map((i) => (
                      <button
                        key={presets[i]?.job_id || i}
                        type="button"
                        onClick={() => presets[i] && setActivePresetIdx(i)}
                        className={`overflow-hidden rounded-2xl border transition ${
                          activePresetIdx === i
                            ? 'border-[#D95D39] ring-2 ring-[#D95D39]/40'
                            : 'border-white/40 opacity-85 hover:opacity-100 dark:border-white/10'
                        }`}
                      >
                        {presets[i] && (
                          <img
                            src={presets[i].thumbnail_url}
                            alt={presets[i].title}
                            className="h-full w-full object-cover"
                          />
                        )}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Title, region & context */}
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-wider text-[#D95D39]">
                    {activeMeta?.region}
                  </p>
                  <h1 className="mt-0.5 text-lg font-bold leading-snug tracking-tight text-[#111315] dark:text-[#F4F4F5]">
                    {activePreset.title}
                  </h1>
                  <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-[#374151] dark:text-[#D4D4D8]">
                    {activeMeta?.blurb}
                  </p>
                </div>

                {/* 3 Crisp Metric Mini-Tiles */}
                <div className="grid grid-cols-3 gap-1.5">
                  <div className="rounded-xl border border-black/[0.06] bg-white/50 px-2.5 py-2 dark:border-white/10 dark:bg-white/[0.06]">
                    <div className="text-[10px] font-medium text-[#4B5563] dark:text-[#A1A1AA]">
                      Distance
                    </div>
                    <div className="num-tab mt-0.5 text-xs font-bold text-[#111315] dark:text-[#F4F4F5]">
                      {Number(activePreset.distance_km).toFixed(1)} km
                    </div>
                  </div>
                  <div className="rounded-xl border border-black/[0.06] bg-white/50 px-2.5 py-2 dark:border-white/10 dark:bg-white/[0.06]">
                    <div className="text-[10px] font-medium text-[#4B5563] dark:text-[#A1A1AA]">
                      Duration
                    </div>
                    <div className="num-tab mt-0.5 text-xs font-bold text-[#111315] dark:text-[#F4F4F5]">
                      {formatTimeSec(activePreset.duration_sec)}
                    </div>
                  </div>
                  <div className="rounded-xl border border-black/[0.06] bg-white/50 px-2.5 py-2 dark:border-white/10 dark:bg-white/[0.06]">
                    <div className="text-[10px] font-medium text-[#4B5563] dark:text-[#A1A1AA]">
                      GPS Source
                    </div>
                    <div className="mt-0.5 text-xs font-bold capitalize text-[#111315] dark:text-[#F4F4F5]">
                      {activePreset.gps_source === 'interpolated' ? 'OSM Synth' : 'Real GNSS'}
                    </div>
                  </div>
                </div>

                {/* Subtle Rounded Chip Tags */}
                <div className="flex flex-wrap gap-1.5">
                  <span className="rounded-full border border-black/[0.08] bg-white/45 px-2.5 py-0.5 text-[10px] font-medium text-[#1F2937] dark:border-white/12 dark:bg-white/[0.06] dark:text-[#D4D4D8]">
                    {getConditionMeta(activePreset.condition).label}
                  </span>
                  <span className="rounded-full border border-black/[0.08] bg-white/45 px-2.5 py-0.5 text-[10px] font-medium text-[#1F2937] dark:border-white/12 dark:bg-white/[0.06] dark:text-[#D4D4D8]">
                    IRC-73 Physics
                  </span>
                  <span className="rounded-full border border-black/[0.08] bg-white/45 px-2.5 py-0.5 text-[10px] font-medium text-[#1F2937] dark:border-white/12 dark:bg-white/[0.06] dark:text-[#D4D4D8]">
                    DRSC BoQ
                  </span>
                </div>
              </div>

              {/* Bottom Score + Pill CTA with Circular Arrow Badge */}
              <div className="flex items-center justify-between gap-2 border-t border-black/[0.08] pt-3 dark:border-white/10">
                <div>
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#4B5563] dark:text-[#A1A1AA]">
                    Safety Score
                  </div>
                  <div className="num-tab text-xl font-bold text-[#111315] dark:text-[#F4F4F5]">
                    {previewTelemetry?.summary?.safety_score ?? '—'}
                    <span className="text-xs font-medium text-[#4B5563] dark:text-[#A1A1AA]"> /100</span>
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => onOpenAudit(activePreset.job_id)}
                  className="group inline-flex items-center gap-2.5 rounded-full bg-[#18181B] py-1.5 pl-4 pr-1.5 text-xs font-semibold text-white shadow-md transition hover:bg-[#D95D39] dark:bg-[#F4F4F5] dark:text-[#18181B] dark:hover:bg-[#D95D39] dark:hover:text-white"
                >
                  <span>Launch Audit</span>
                  <span className="flex h-7 w-7 items-center justify-center rounded-full bg-white text-[#18181B] transition-transform group-hover:translate-x-0.5 dark:bg-[#18181B] dark:text-white">
                    <ArrowRight className="h-3.5 w-3.5" />
                  </span>
                </button>
              </div>
            </div>
          )}
        </aside>
      </div>

      {/* Upload Dashcam Slide-Over Glass Sheet */}
      {uploadOpen && (
        <div className="fixed inset-0 z-[1200] flex justify-end p-3 sm:p-5" role="dialog" aria-modal="true">
          <div
            className="absolute inset-0 bg-black/35 backdrop-blur-sm"
            onClick={() => setUploadOpen(false)}
            aria-hidden="true"
          />
          <form
            onSubmit={handleSubmit}
            className="spatial-card relative flex h-full w-full max-w-md flex-col justify-between overflow-y-auto rounded-3xl p-6"
          >
            <div className="space-y-4">
              <div className="flex items-start justify-between border-b border-black/[0.06] pb-4 dark:border-white/10">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-[#D95D39]">
                    New Dashcam Audit
                  </p>
                  <h2 className="text-lg font-bold text-[#161618] dark:text-[#F4F4F5]">
                    Upload Footage
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => setUploadOpen(false)}
                  aria-label="Close upload sheet"
                  className="rounded-full border border-black/10 p-1.5 text-[#52525B] hover:bg-black/5 dark:border-white/15 dark:text-[#D4D4D8] dark:hover:bg-white/10"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div>
                <label htmlFor="upload-title" className="mb-1 block text-xs font-medium text-[#3F3F46] dark:text-[#D4D4D8]">
                  Corridor Title
                </label>
                <input
                  id="upload-title"
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g., NH-48 Ambur Bypass Run"
                  className="w-full rounded-xl border border-black/10 bg-white/70 px-3.5 py-2.5 text-sm text-[#161618] focus:border-[#D95D39] focus:outline-none dark:border-white/12 dark:bg-white/[0.06] dark:text-[#F4F4F5]"
                />
              </div>

              <label
                htmlFor="video-file-sheet"
                className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-dashed border-[#D95D39]/50 bg-[#D95D39]/[0.06] px-4 py-3 text-xs transition hover:border-[#D95D39]"
              >
                <span className="flex items-center gap-2 truncate text-[#161618] dark:text-[#F4F4F5]">
                  <FileVideo className="h-4 w-4 shrink-0 text-[#D95D39]" />
                  <span className="truncate font-medium">
                    {videoFile
                      ? videoFile.name
                      : USE_MOCK
                        ? 'Select .mp4 dashcam video (or paste URL below)'
                        : 'Select .mp4 dashcam video (Required for live backend)'}
                  </span>
                </span>
                <span className="shrink-0 font-semibold text-[#D95D39]">Browse</span>
                <input
                  id="video-file-sheet"
                  type="file"
                  accept=".mp4,video/mp4"
                  className="hidden"
                  onChange={(e) => setVideoFile(e.target.files?.[0] || null)}
                />
              </label>

              <div>
                <label htmlFor="upload-video-url" className="mb-1 block text-xs font-medium text-[#3F3F46] dark:text-[#D4D4D8]">
                  {USE_MOCK ? 'Or Paste YouTube / Video URL' : 'Preview URL (Mock/Local Demo Only)'}
                </label>
                <input
                  id="upload-video-url"
                  type="url"
                  value={videoUrlInput}
                  onChange={(e) => setVideoUrlInput(e.target.value)}
                  placeholder="https://www.youtube.com/watch?v=..."
                  className="w-full rounded-xl border border-black/10 bg-white/70 px-3.5 py-2 text-xs text-[#161618] focus:border-[#D95D39] focus:outline-none dark:border-white/12 dark:bg-white/[0.06] dark:text-[#F4F4F5]"
                />
              </div>

              <label
                htmlFor="gps-file-sheet"
                className="flex cursor-pointer items-center justify-between gap-2 rounded-2xl border border-dashed border-black/15 bg-white/40 px-4 py-3 text-xs transition hover:border-black/30 dark:border-white/15 dark:bg-white/[0.04]"
              >
                <span className="flex items-center gap-2 truncate text-[#52525B] dark:text-[#D4D4D8]">
                  <MapPin className="h-4 w-4 shrink-0" />
                  <span className="truncate font-medium">
                    {gpsFile ? gpsFile.name : 'Optional .csv / .gpx GPS track'}
                  </span>
                </span>
                {gpsFile ? (
                  <button
                    type="button"
                    onClick={(e) => {
                      e.preventDefault()
                      setGpsFile(null)
                    }}
                    className="font-semibold text-[#C92A2A]"
                  >
                    Clear
                  </button>
                ) : (
                  <span className="font-semibold text-[#161618] dark:text-[#F4F4F5]">Browse</span>
                )}
                <input
                  id="gps-file-sheet"
                  type="file"
                  accept=".csv,.gpx,text/csv,application/gpx+xml"
                  className="hidden"
                  onChange={(e) => setGpsFile(e.target.files?.[0] || null)}
                />
              </label>

              {useSyntheticGps && (
                <div className="space-y-3 rounded-2xl border border-black/[0.06] bg-white/50 p-3.5 dark:border-white/10 dark:bg-white/[0.04]">
                  <div>
                    <label htmlFor="sheet-corridor" className="mb-1 block text-xs font-medium text-[#161618] dark:text-[#F4F4F5]">
                      OSM Alignment (Synthetic GPS)
                    </label>
                    <select
                      id="sheet-corridor"
                      value={corridorId}
                      onChange={(e) => setCorridorId(e.target.value)}
                      className="w-full rounded-xl border border-black/10 bg-white px-3 py-2 text-xs text-[#161618] dark:border-white/12 dark:bg-zinc-900 dark:text-[#F4F4F5]"
                    >
                      {corridors.map((c) => (
                        <option key={c.corridor_id} value={c.corridor_id}>
                          {c.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium text-[#52525B] dark:text-[#A1A1AA]">
                        Assumed Speed
                      </span>
                      <span className="num-tab font-bold text-[#D95D39]">
                        {assumedSpeed} km/h
                      </span>
                    </div>
                    <input
                      type="range"
                      min={30}
                      max={110}
                      step={5}
                      value={assumedSpeed}
                      onChange={(e) => setAssumedSpeed(Number(e.target.value))}
                      className="mt-1.5 w-full cursor-pointer accent-[#D95D39]"
                    />
                  </div>
                </div>
              )}

              <label className="flex cursor-pointer items-start gap-2.5 rounded-2xl border border-black/[0.06] bg-white/50 p-3.5 text-xs dark:border-white/10 dark:bg-white/[0.04]">
                <input
                  type="checkbox"
                  checked={isWetOrLowVis}
                  onChange={(e) => setIsWetOrLowVis(e.target.checked)}
                  className="mt-0.5 h-4 w-4 rounded accent-[#D95D39]"
                />
                <div>
                  <div className="font-semibold text-[#161618] dark:text-[#F4F4F5]">
                    Wet Pavement / Low Visibility
                  </div>
                  <p className="text-[#6B6B70] dark:text-[#A1A1AA]">
                    Applies conservative monsoon friction factor (f ≈ 0.26).
                  </p>
                </div>
              </label>

              {formError && (
                <div className="flex items-center gap-2 rounded-xl border border-[#DC2626]/30 bg-[#FEF2F2] px-3 py-2 text-xs text-[#B91C1C] dark:bg-[#DC2626]/10 dark:text-[#FCA5A5]">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  <span>{formError}</span>
                </div>
              )}

              {jobState && (
                <div className="space-y-1.5 rounded-2xl border border-black/[0.06] bg-white/60 p-3.5 dark:border-white/10 dark:bg-white/[0.05]">
                  <div className="flex items-center justify-between text-xs">
                    <span className="inline-flex items-center gap-1.5 font-semibold text-[#161618] dark:text-[#F4F4F5]">
                      {jobState.status === 'completed' ? (
                        <CheckCircle2 className="h-3.5 w-3.5 text-[#15803D]" />
                      ) : (
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-[#D95D39]" />
                      )}
                      {jobState.status.charAt(0).toUpperCase() + jobState.status.slice(1)}
                    </span>
                    <span className="num-tab font-semibold">{Math.round(jobState.progress || 0)}%</span>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-black/10 dark:bg-white/10">
                    <div
                      className="h-full rounded-full bg-[#D95D39] transition-all duration-500"
                      style={{ width: `${Math.max(5, Math.min(100, jobState.progress || 0))}%` }}
                    />
                  </div>
                  <p className="text-[11px] text-[#6B6B70] dark:text-[#A1A1AA]">
                    {jobState.current_step}
                  </p>
                </div>
              )}
            </div>

            <button
              type="submit"
              disabled={submitting}
              className="mt-5 flex w-full items-center justify-center gap-2 rounded-full bg-[#18181B] px-5 py-3 text-sm font-semibold text-white transition hover:bg-[#D95D39] disabled:opacity-60 dark:bg-[#F4F4F5] dark:text-[#18181B] dark:hover:bg-[#D95D39] dark:hover:text-white"
            >
              {submitting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Processing Audit...
                </>
              ) : (
                <>
                  <Upload className="h-4 w-4" />
                  Start Safety Audit
                </>
              )}
            </button>
          </form>
        </div>
      )}
    </div>
  )
}
