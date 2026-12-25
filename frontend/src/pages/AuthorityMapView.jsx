import { Fragment, useEffect, useMemo, useState } from 'react'
import {
  AlertCircle,
  BarChart3,
  Download,
  ExternalLink,
  Loader2,
  Printer,
} from 'lucide-react'
import {
  CircleMarker,
  MapContainer,
  Polyline,
  Popup,
} from 'react-leaflet'
import {
  fetchAuditExport,
  fetchAuditInterventions,
  fetchAuditMap,
  fetchAuditTelemetry,
} from '../api/client.js'
import BenchmarksDrawer from '../components/BenchmarksDrawer.jsx'
import { MapBasemapLayers, MapBasemapSwitcher } from '../components/MapBasemap.jsx'
import { FitBounds, RecenterMap, SpatialZoomControls } from '../components/MapHelpers.jsx'
import { BRAND } from '../config/brand.js'
import {
  formatINR,
  formatTimeSec,
  getRiskColor,
  getSeverityClasses,
} from '../utils/formatters.js'

export default function AuthorityMapView({
  jobId,
  onSummaryLoaded,
  onJumpToAnalyzer,
}) {
  const [mapData, setMapData] = useState(null)
  const [interventions, setInterventions] = useState(null)
  const [telemetryMeta, setTelemetryMeta] = useState(null)
  const [selectedBlackspotId, setSelectedBlackspotId] = useState(null)
  const [basemap, setBasemap] = useState('satellite')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [benchmarksOpen, setBenchmarksOpen] = useState(false)
  const [exporting, setExporting] = useState(false)

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setError(null)
      try {
        const [m, boq, tel] = await Promise.all([
          fetchAuditMap(jobId),
          fetchAuditInterventions(jobId),
          fetchAuditTelemetry(jobId),
        ])
        if (!active) return
        setMapData(m)
        setInterventions(boq)
        setTelemetryMeta(tel)
        setSelectedBlackspotId(m?.blackspots?.[0]?.blackspot_id || null)
        onSummaryLoaded?.(tel)
      } catch (err) {
        if (active) setError(err?.message || 'Failed to load authority map and BoQ')
      } finally {
        if (active) setLoading(false)
      }
    }
    if (jobId) load()
    return () => {
      active = false
    }
  }, [jobId, onSummaryLoaded])

  const fitCoords = useMemo(() => {
    if (!mapData?.segments?.length) return []
    return mapData.segments.flatMap((seg) => seg.coords || [])
  }, [mapData])

  const blackspots = useMemo(() => mapData?.blackspots || [], [mapData])
  const selectedBlackspot = useMemo(
    () =>
      blackspots.find((bs) => bs.blackspot_id === selectedBlackspotId) ||
      blackspots[0] ||
      null,
    [blackspots, selectedBlackspotId],
  )

  async function handleExportJson() {
    setExporting(true)
    try {
      const bundle = await fetchAuditExport(jobId)
      const blob = new Blob([JSON.stringify(bundle, null, 2)], {
        type: 'application/json',
      })
      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `${BRAND.slug}-${jobId}-audit.json`
      document.body.appendChild(anchor)
      anchor.click()
      anchor.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err?.message || 'Failed to export JSON audit bundle')
    } finally {
      setExporting(false)
    }
  }

  if (loading) {
    return (
      <div className="grid gap-4 lg:grid-cols-12">
        <div className="spatial-card h-[calc(100vh-120px)] max-h-[640px] min-h-[500px] animate-pulse rounded-[26px] lg:col-span-7" />
        <div className="spatial-card h-[calc(100vh-120px)] max-h-[640px] min-h-[500px] animate-pulse rounded-3xl lg:col-span-5" />
      </div>
    )
  }

  if (error || !mapData || !interventions) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-[#DC2626]/30 bg-[#FEF2F2] p-4 text-sm text-[#B91C1C] dark:bg-[#DC2626]/10 dark:text-[#FCA5A5]">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span>{error || 'Unable to render authority map view.'}</span>
      </div>
    )
  }

  const totalCost = interventions.total_estimated_cost_inr || 0
  const items = interventions.items || []
  const criticalCount = blackspots.filter((b) => String(b.severity).toUpperCase() === 'CRITICAL').length

  return (
    <div className="space-y-5">
      {/* Print-Only DRSC Executive Header */}
      <div className="hidden border-b-2 border-[#161618] pb-4 print:block">
        <div className="flex items-start justify-between">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-widest text-[#6B6B70]">
              {BRAND.name} · {BRAND.tagline}
            </p>
            <h1 className="mt-1 text-2xl font-bold text-[#161618]">
              DRSC Corridor Road Safety Audit Brief
            </h1>
            <p className="mt-0.5 text-sm text-[#6B6B70]">{telemetryMeta?.title || jobId}</p>
          </div>
          <div className="num-tab text-right text-xs text-[#6B6B70]">
            <div>Audit ID: <strong className="text-[#161618]">{jobId}</strong></div>
            <div>Safety Score: <strong className="text-[#161618]">{telemetryMeta?.summary?.safety_score ?? '—'}/100</strong></div>
            <div>Est. Budget: <strong className="text-[#161618]">{formatINR(totalCost)}</strong></div>
            <div>Date: {new Date().toLocaleDateString('en-IN')}</div>
          </div>
        </div>
      </div>

      {/* Split Spatial Layout: Left 60% Full-Bleed Map / Right 40% Rounded Side Inspector */}
      <div className="grid gap-4 lg:grid-cols-12">
        {/* LEFT 60% (7 cols) — Full-Bleed Rounded Leaflet Map */}
        <section
          className={`print-break-avoid relative h-[calc(100vh-120px)] max-h-[640px] min-h-[500px] overflow-hidden rounded-[26px] border border-white/60 shadow-[0_16px_42px_rgba(0,0,0,0.12)] lg:col-span-7 dark:border-white/12 dark:shadow-[0_20px_50px_rgba(0,0,0,0.5)] print:h-[340px] map-mode-${basemap} ${
            basemap !== 'satellite' ? 'map-invertible' : ''
          }`}
        >
          <MapContainer
            center={mapData.center || [12.54, 78.2]}
            zoom={13}
            zoomControl={false}
            className="h-full w-full"
            scrollWheelZoom={true}
          >
            <MapBasemapLayers mode={basemap} />
            {fitCoords.length > 0 ? (
              <FitBounds coords={fitCoords} padding={[56, 56]} />
            ) : (
              <RecenterMap center={mapData.center} zoom={13} />
            )}
            <SpatialZoomControls fitCoords={fitCoords} />

            {(mapData.segments || []).map((seg, idx) => (
              <Fragment key={`${seg.t_sec}-${idx}`}>
                <Polyline
                  positions={seg.coords}
                  interactive={false}
                  pathOptions={{
                    color: basemap === 'satellite' ? '#FFFFFF' : '#09090B',
                    weight: 8,
                    opacity: 0.45,
                  }}
                />
                <Polyline
                  positions={seg.coords}
                  pathOptions={{
                    color: getRiskColor(seg.risk_level),
                    weight: 4.5,
                    opacity: 0.96,
                  }}
                />
              </Fragment>
            ))}

            {blackspots.map((bs) => {
              const isSelected = bs.blackspot_id === selectedBlackspot?.blackspot_id
              return (
                <CircleMarker
                  key={bs.blackspot_id}
                  center={[bs.lat, bs.lon]}
                  radius={isSelected ? 12 : 8.5}
                  pathOptions={{
                    color: '#FFFFFF',
                    weight: 2.5,
                    fillColor:
                      String(bs.severity).toUpperCase() === 'CRITICAL' ? '#C92A2A' : '#B45309',
                    fillOpacity: 1,
                  }}
                  eventHandlers={{
                    click: () => setSelectedBlackspotId(bs.blackspot_id),
                  }}
                >
                  <Popup maxWidth={270}>
                    <div className="w-[248px] overflow-hidden">
                      {bs.snapshot_url && (
                        <img
                          src={bs.snapshot_url}
                          alt={bs.primary_cause}
                          className="h-28 w-full object-cover"
                        />
                      )}
                      <div className="space-y-1.5 p-3">
                        <div className="num-tab flex items-center justify-between text-xs font-semibold">
                          <span>{bs.blackspot_id}</span>
                          <span className="text-[#C92A2A]">
                            +{bs.peak_speed_excess_kmh ?? bs.peak_excess_kmh ?? 0} km/h
                          </span>
                        </div>
                        <p className="text-xs font-semibold leading-snug">{bs.primary_cause}</p>
                        <button
                          type="button"
                          onClick={() => onJumpToAnalyzer?.(bs.start_sec)}
                          className="num-tab inline-flex items-center gap-1 pt-0.5 text-[11px] font-semibold text-[#D95D39] hover:underline"
                        >
                          Inspect Frame at t={bs.start_sec}s
                          <ExternalLink className="h-3 w-3" />
                        </button>
                      </div>
                    </div>
                  </Popup>
                </CircleMarker>
              )
            })}
          </MapContainer>

          {/* Floating Smoked-Glass Hazard Summary Pill */}
          <div className="pointer-events-none absolute left-4 top-4 z-[450] flex flex-wrap items-center gap-2">
            <div className="spatial-pill rounded-full px-4 py-2 text-xs font-semibold text-[#161618] dark:text-[#F4F4F5]">
              {criticalCount} Critical Blackspots
            </div>
            <div className="spatial-pill flex items-center gap-3 rounded-full px-3.5 py-2 text-[11px] font-medium">
              <span className="text-[#15803D] dark:text-[#4ADE80]">— Safe</span>
              <span className="text-[#B45309] dark:text-[#FCD34D]">— Caution</span>
              <span className="text-[#C92A2A] dark:text-[#FCA5A5]">— Critical</span>
            </div>
          </div>

          {/* Floating Basemap Switcher (top-right, clear of legend & zoom controls) */}
          <div className="pointer-events-none absolute right-4 top-4 z-[460]">
            <MapBasemapSwitcher
              mode={basemap}
              onChange={setBasemap}
              className="pointer-events-auto"
            />
          </div>

          {/* Floating Selected Blackspot Callout Card on Map */}
          {selectedBlackspot && (
            <div className="spatial-card absolute bottom-4 left-4 z-[460] hidden w-60 overflow-hidden rounded-2xl p-1.5 sm:block print:hidden">
              {selectedBlackspot.snapshot_url && (
                <img
                  src={selectedBlackspot.snapshot_url}
                  alt={selectedBlackspot.primary_cause}
                  className="h-24 w-full rounded-xl object-cover"
                />
              )}
              <div className="px-2 pb-1 pt-2">
                <div className="num-tab flex items-center justify-between text-[10px] font-semibold">
                  <span className="text-[#4B5563] dark:text-[#A1A1AA]">
                    {selectedBlackspot.blackspot_id}
                  </span>
                  <span className="text-[#C92A2A] dark:text-[#FCA5A5]">
                    +{selectedBlackspot.peak_speed_excess_kmh ?? selectedBlackspot.peak_excess_kmh ?? 0} km/h
                  </span>
                </div>
                <p className="mt-0.5 line-clamp-2 text-[11px] font-bold leading-snug text-[#111315] dark:text-[#F4F4F5]">
                  {selectedBlackspot.primary_cause}
                </p>
              </div>
            </div>
          )}
        </section>

        {/* RIGHT 40% (5 cols) — Floating Rounded Side Inspector & Countermeasure Stack */}
        <aside className="spatial-card flex flex-col justify-between overflow-hidden rounded-3xl p-4 lg:col-span-5 lg:h-[calc(100vh-120px)] lg:max-h-[640px] lg:min-h-[500px] print:h-auto">
          <div className="flex min-h-0 flex-1 flex-col gap-3">
            {/* Title & Actions */}
            <div className="space-y-2.5 border-b border-black/[0.08] pb-3 dark:border-white/10">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#D95D39]">
                  DRSC Brief & BoQ
                </p>
                <h1 className="mt-0.5 text-lg font-bold tracking-tight text-[#111315] dark:text-[#F4F4F5]">
                  {telemetryMeta?.title || jobId}
                </h1>
              </div>

              <div className="flex flex-wrap gap-2 print:hidden">
                <button
                  type="button"
                  onClick={() => setBenchmarksOpen(true)}
                  className="inline-flex items-center gap-1.5 rounded-full border border-black/10 bg-white/60 px-3 py-1.5 text-xs font-medium text-[#161618] transition hover:border-[#D95D39]/60 dark:border-white/15 dark:bg-white/[0.06] dark:text-[#F4F4F5]"
                >
                  <BarChart3 className="h-3.5 w-3.5 text-[#D95D39]" />
                  Benchmarks
                </button>
                <button
                  type="button"
                  onClick={handleExportJson}
                  disabled={exporting}
                  className="inline-flex items-center gap-1.5 rounded-full border border-black/10 bg-white/60 px-3 py-1.5 text-xs font-medium text-[#161618] transition hover:border-[#D95D39]/60 disabled:opacity-60 dark:border-white/15 dark:bg-white/[0.06] dark:text-[#F4F4F5]"
                >
                  {exporting ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Download className="h-3.5 w-3.5" />
                  )}
                  Export JSON
                </button>
                <button
                  type="button"
                  onClick={() => window.print()}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#18181B] px-3.5 py-1.5 text-xs font-semibold text-white transition hover:bg-[#D95D39] dark:bg-[#F4F4F5] dark:text-[#18181B] dark:hover:bg-[#D95D39] dark:hover:text-white"
                >
                  <Printer className="h-3.5 w-3.5" />
                  Print DRSC PDF
                </button>
              </div>
            </div>

            {/* Selected Blackspot Evidence Card */}
            {selectedBlackspot && (
              <div className="print-break-avoid rounded-2xl border border-black/[0.06] bg-white/45 p-3 dark:border-white/10 dark:bg-white/[0.05]">
                <div className="mb-2 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1">
                    {blackspots.map((bs, idx) => (
                      <button
                        key={bs.blackspot_id}
                        type="button"
                        onClick={() => setSelectedBlackspotId(bs.blackspot_id)}
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold transition ${
                          bs.blackspot_id === selectedBlackspot.blackspot_id
                            ? 'bg-[#D95D39] text-white'
                            : 'text-[#6B6B70] hover:bg-black/5 dark:text-[#A1A1AA] dark:hover:bg-white/10'
                        }`}
                      >
                        BS-{idx + 1}
                      </button>
                    ))}
                  </div>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${getSeverityClasses(selectedBlackspot.severity)} dark:bg-white/[0.07] dark:border-white/15`}
                  >
                    {selectedBlackspot.severity}
                  </span>
                </div>

                <h2 className="text-sm font-bold leading-snug text-[#161618] dark:text-[#F4F4F5]">
                  {selectedBlackspot.primary_cause}
                </h2>
                <p className="mt-1 text-xs leading-relaxed text-[#52525B] dark:text-[#A1A1AA]">
                  {selectedBlackspot.description}
                </p>

                <div className="mt-3 flex items-center justify-between gap-2 border-t border-black/[0.06] pt-2.5 text-xs dark:border-white/10">
                  <span className="num-tab text-[#6B6B70] dark:text-[#A1A1AA]">
                    Window {formatTimeSec(selectedBlackspot.start_sec)}–{formatTimeSec(selectedBlackspot.end_sec)}
                  </span>
                  <button
                    type="button"
                    onClick={() => onJumpToAnalyzer?.(selectedBlackspot.start_sec)}
                    className="inline-flex items-center gap-1 font-semibold text-[#D95D39] hover:underline print:hidden"
                  >
                    Inspect Frame at t={selectedBlackspot.start_sec}s
                    <ExternalLink className="h-3 w-3" />
                  </button>
                </div>
              </div>
            )}

            {/* DDHI Countermeasure Stacked Cards (Journey-style BoQ) */}
            <div className="flex min-h-0 flex-1 flex-col">
              <div className="mb-2 flex items-center justify-between px-0.5">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-[#6B6B70] dark:text-[#A1A1AA]">
                  Countermeasure Plan ({items.length})
                </h2>
                <span className="text-[11px] text-[#6B6B70] dark:text-[#A1A1AA]">IRC BoQ</span>
              </div>

              <div className="flex-1 space-y-2.5 overflow-y-auto pr-1">
                {items.map((item, idx) => {
                  const isSelected = item.blackspot_id === selectedBlackspot?.blackspot_id
                  return (
                    <button
                      key={`${item.blackspot_id}-${idx}`}
                      type="button"
                      onClick={() => setSelectedBlackspotId(item.blackspot_id)}
                      className={`print-break-avoid flex w-full flex-col gap-1.5 rounded-2xl border p-3.5 text-left transition ${
                        isSelected
                          ? 'border-[#D95D39]/70 bg-[#D95D39]/[0.09]'
                          : 'border-black/[0.06] bg-white/55 hover:border-[#D95D39]/40 dark:border-white/10 dark:bg-white/[0.04] dark:hover:bg-white/[0.07]'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <span className="text-xs font-semibold leading-snug text-[#161618] dark:text-[#F4F4F5]">
                          {item.recommended_fix}
                        </span>
                        <span className="num-tab shrink-0 text-sm font-bold text-[#161618] dark:text-[#F4F4F5]">
                          {formatINR(item.unit_cost_inr)}
                        </span>
                      </div>
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <span
                          className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                            String(item.priority).startsWith('P1')
                              ? 'border-[#FECACA] bg-[#FEF2F2] text-[#C92A2A] dark:border-[#EF4444]/30 dark:bg-[#EF4444]/15 dark:text-[#FCA5A5]'
                              : 'border-[#FDE68A] bg-[#FFFBEB] text-[#B45309] dark:border-[#F59E0B]/30 dark:bg-[#F59E0B]/15 dark:text-[#FCD34D]'
                          }`}
                        >
                          {item.priority}
                        </span>
                        <span className="font-medium text-[#15803D] dark:text-[#4ADE80]">
                          {item.expected_impact}
                        </span>
                      </div>
                    </button>
                  )
                })}
              </div>
            </div>
          </div>

          {/* Bold Total Estimated Budget Footer Card */}
          <div className="mt-3 flex items-center justify-between rounded-2xl bg-[#18181B] px-4 py-3 text-white dark:bg-white/[0.1]">
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wider text-white/70">
                Total Estimated Budget
              </div>
              <div className="text-[11px] text-white/60">
                {blackspots.length} blackspots · {items.length} interventions
              </div>
            </div>
            <div className="num-tab text-xl font-bold tracking-tight">
              {formatINR(totalCost)}
            </div>
          </div>
        </aside>
      </div>

      <BenchmarksDrawer open={benchmarksOpen} onClose={() => setBenchmarksOpen(false)} />
    </div>
  )
}
