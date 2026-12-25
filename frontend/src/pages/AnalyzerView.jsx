import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  Compass,
  Pause,
  Play,
  RotateCcw,
} from 'lucide-react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  Legend,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { fetchAuditTelemetry, fetchPresets } from '../api/client.js'
import { RiskPill } from '../components/StatusPill.jsx'
import YouTubeSyncPlayer from '../components/YouTubeSyncPlayer.jsx'
import {
  computeCriticalIntervals,
  extractYouTubeId,
  findNearestTimelinePoint,
  formatDetectionLabel,
  formatSpeedMargin,
  formatTimeSec,
  getConditionMeta,
} from '../utils/formatters.js'

const CLIP_LABELS = {
  preset_01_day_rural: 'NH-16 Day Curve',
  preset_02_night_glare: 'NH-48 Night Glare',
  preset_03_rain_low_vis: 'SH-1 Monsoon Rain',
  preset_satara_rural: 'Satara Rural (70mai)',
  'preset-ecr-night': 'ECR Night Glare',
  'preset-nh44-rain': 'NH-44 Monsoon Rain',
}

function SafetyRing({ score }) {
  const clamped = Math.max(0, Math.min(100, Number(score) || 0))
  const radius = 33
  const circumference = 2 * Math.PI * radius
  const strokeDashoffset = circumference * (1 - clamped / 100)

  return (
    <div className="relative flex h-20 w-20 shrink-0 items-center justify-center">
      <svg width="80" height="80" viewBox="0 0 80 80" className="-rotate-90">
        <defs>
          <linearGradient id="safetyRingGrad" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#F59E0B" />
            <stop offset="100%" stopColor="#D95D39" />
          </linearGradient>
        </defs>
        <circle
          cx="40"
          cy="40"
          r={radius}
          fill="none"
          stroke="currentColor"
          strokeWidth="7"
          className="text-black/[0.08] dark:text-white/10"
        />
        <circle
          cx="40"
          cy="40"
          r={radius}
          fill="none"
          stroke="url(#safetyRingGrad)"
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={strokeDashoffset}
          className="transition-all duration-700 ease-out"
        />
      </svg>
      <div className="absolute flex flex-col items-center leading-none">
        <span className="num-tab text-xl font-bold text-[#111315] dark:text-[#F4F4F5]">
          {clamped}
        </span>
        <span className="text-[9px] font-medium text-[#4B5563] dark:text-[#A1A1AA]">
          Score
        </span>
      </div>
    </div>
  )
}

function CustomChartTooltip({ active, payload, label }) {
  if (!active || !payload || payload.length === 0) return null
  const pt = payload[0]?.payload
  const margin = pt ? formatSpeedMargin(pt.actual_speed_kmh, pt.safe_speed_kmh) : null
  return (
    <div className="spatial-pill rounded-2xl p-2.5 text-xs">
      <div className="mb-1.5 flex items-center justify-between gap-4 border-b border-black/[0.08] pb-1 dark:border-white/10">
        <span className="num-tab font-semibold text-[#111315] dark:text-[#F4F4F5]">
          {formatTimeSec(label)}
        </span>
        <RiskPill level={pt?.risk_level} />
      </div>
      <div className="space-y-0.5">
        <div className="flex justify-between gap-4">
          <span className="text-[#4B5563] dark:text-[#A1A1AA]">Actual</span>
          <span className="num-tab font-semibold text-[#D95D39]">{pt?.actual_speed_kmh} km/h</span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-[#4B5563] dark:text-[#A1A1AA]">IRC V_safe</span>
          <span className="num-tab font-semibold text-[#15803D] dark:text-[#4ADE80]">
            {pt?.safe_speed_kmh} km/h
          </span>
        </div>
        <div className="flex justify-between gap-4">
          <span className="text-[#4B5563] dark:text-[#A1A1AA]">Posted</span>
          <span className="num-tab text-[#4B5563] dark:text-[#A1A1AA]">
            {pt?.posted_speed_kmh} km/h
          </span>
        </div>
        {margin && (
          <div className={`pt-0.5 text-[11px] font-semibold ${margin.colorClass}`}>
            {margin.text}
          </div>
        )}
      </div>
    </div>
  )
}

export default function AnalyzerView({
  jobId,
  isDark = false,
  onSelectAudit,
  seekTargetSec,
  onClearSeekTarget,
  onSummaryLoaded,
  onOpenMap,
}) {
  const [presets, setPresets] = useState([])
  const [telemetry, setTelemetry] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  const [currentTimeSec, setCurrentTimeSec] = useState(0)
  const [isPlaying, setIsPlaying] = useState(false)
  const [ytSeekTarget, setYtSeekTarget] = useState(null)
  const videoRef = useRef(null)

  useEffect(() => {
    let active = true
    fetchPresets()
      .then((list) => {
        if (active && Array.isArray(list)) setPresets(list)
      })
      .catch(() => {})
    return () => {
      active = false
    }
  }, [])

  useEffect(() => {
    let active = true
    async function load() {
      setLoading(true)
      setError(null)
      setIsPlaying(false)
      setCurrentTimeSec(0)
      setYtSeekTarget(null)
      try {
        const data = await fetchAuditTelemetry(jobId)
        if (!active) return
        setTelemetry(data)
        onSummaryLoaded?.(data)
      } catch (err) {
        if (active) setError(err?.message || 'Failed to load audit telemetry')
      } finally {
        if (active) setLoading(false)
      }
    }
    if (jobId) load()
    return () => {
      active = false
    }
  }, [jobId, onSummaryLoaded])

  const timeline = useMemo(() => telemetry?.timeline || [], [telemetry])
  const durationSec = telemetry?.summary?.duration_sec || timeline[timeline.length - 1]?.t_sec || 0
  const youtubeId = useMemo(() => extractYouTubeId(telemetry?.video_url), [telemetry?.video_url])
  const isYouTube = Boolean(youtubeId)
  const hasRealVideo = Boolean(telemetry?.video_url) && !isYouTube

  useEffect(() => {
    if (hasRealVideo || isYouTube || !isPlaying || durationSec <= 0) return
    const timer = setInterval(() => {
      setCurrentTimeSec((prev) => {
        if (prev + 1 >= durationSec) {
          setIsPlaying(false)
          return durationSec
        }
        return prev + 1
      })
    }, 500)
    return () => clearInterval(timer)
  }, [hasRealVideo, isYouTube, isPlaying, durationSec])

  function seekTo(sec) {
    const clamped = Math.max(0, Math.min(durationSec || 0, Number(sec) || 0))
    setCurrentTimeSec(clamped)
    if (isYouTube) {
      setYtSeekTarget({ sec: clamped, id: Date.now() })
    } else if (hasRealVideo && videoRef.current) {
      videoRef.current.currentTime = clamped
    }
  }

  useEffect(() => {
    if (seekTargetSec == null || loading || !telemetry) return
    const timer = setTimeout(() => {
      seekTo(seekTargetSec)
      onClearSeekTarget?.()
    }, 0)
    return () => clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [seekTargetSec, loading, telemetry])

  const activePoint = useMemo(
    () => findNearestTimelinePoint(timeline, currentTimeSec),
    [timeline, currentTimeSec],
  )
  const criticalIntervals = useMemo(() => computeCriticalIntervals(timeline), [timeline])

  const incidentLog = useMemo(() => {
    return timeline
      .filter(
        (pt) =>
          pt.risk_level === 'CRITICAL' ||
          pt.risk_level === 'CAUTION' ||
          (pt.detections && pt.detections.length > 0),
      )
      .slice(0, 24)
  }, [timeline])

  function togglePlayPause() {
    if (hasRealVideo && videoRef.current) {
      if (videoRef.current.paused) {
        videoRef.current.play().catch(() => {})
        setIsPlaying(true)
      } else {
        videoRef.current.pause()
        setIsPlaying(false)
      }
      return
    }
    if (currentTimeSec >= durationSec) setCurrentTimeSec(0)
    setIsPlaying((p) => !p)
  }

  function handleChartClick(state) {
    if (state && state.activeLabel != null) {
      seekTo(Number(state.activeLabel))
    }
  }

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="spatial-card h-20 animate-pulse rounded-3xl" />
        <div className="grid gap-4 lg:grid-cols-12">
          <div className="spatial-card h-[340px] animate-pulse rounded-3xl lg:col-span-6" />
          <div className="spatial-card h-[340px] animate-pulse rounded-3xl lg:col-span-6" />
        </div>
        <div className="spatial-card h-[240px] animate-pulse rounded-3xl" />
      </div>
    )
  }

  if (error || !telemetry) {
    return (
      <div className="flex items-center gap-2 rounded-2xl border border-[#DC2626]/30 bg-[#FEF2F2] p-4 text-sm text-[#B91C1C] dark:bg-[#DC2626]/10 dark:text-[#FCA5A5]">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span>{error || 'No telemetry data available.'}</span>
      </div>
    )
  }

  const isSyntheticGps =
    Boolean(telemetry.synthetic_gps_fallback) || telemetry.gps_source === 'interpolated'
  const marginInfo = activePoint
    ? formatSpeedMargin(activePoint.actual_speed_kmh, activePoint.safe_speed_kmh)
    : null
  const condMeta = getConditionMeta(activePoint?.condition)

  return (
    <div className="space-y-4">
      {/* Compact Header Row */}
      <section className="flex flex-col justify-between gap-3 md:flex-row md:items-end">
        <div className="space-y-1.5">
          <p className="num-tab text-xs font-medium text-[#1F2937] dark:text-[#D4D4D8]">
            {condMeta.label} · {telemetry.summary?.distance_km} km ·{' '}
            <span className="font-semibold text-[#C92A2A] dark:text-[#FCA5A5]">
              {telemetry.summary?.critical_seconds} seconds critical
            </span>
          </p>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <h1 className="text-2xl font-bold tracking-tight text-[#111315] dark:text-[#F4F4F5]">
              {telemetry.title}
            </h1>
            {presets.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                {presets.map((preset) => {
                  const active = preset.job_id === jobId
                  return (
                    <button
                      key={preset.job_id}
                      type="button"
                      onClick={() => onSelectAudit?.(preset.job_id)}
                      className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                        active
                          ? 'bg-[#D95D39] text-white shadow-sm'
                          : 'spatial-pill text-[#1F2937] hover:text-[#111315] dark:text-[#D4D4D8] dark:hover:text-white'
                      }`}
                    >
                      {CLIP_LABELS[preset.job_id] || preset.title}
                    </button>
                  )
                })}
              </div>
            )}
          </div>
        </div>

        {/* Compact AI & Physics Insight Card */}
        <div className="spatial-card flex max-w-md items-center justify-between gap-3 rounded-2xl px-4 py-2.5">
          <div className="text-[11px] leading-snug text-[#1F2937] dark:text-[#D4D4D8]">
            <span className="mr-1.5 font-semibold uppercase tracking-wider text-[#D95D39]">
              Insight
            </span>
            Avg{' '}
            <strong className="num-tab text-[#111315] dark:text-[#F4F4F5]">
              {telemetry.summary?.avg_actual_speed_kmh} km/h
            </strong>{' '}
            vs IRC V_safe{' '}
            <strong className="num-tab text-[#15803D] dark:text-[#4ADE80]">
              {telemetry.summary?.avg_safe_speed_kmh} km/h
            </strong>
            . Click chart or incidents to seek.
          </div>
          <button
            type="button"
            onClick={onOpenMap}
            aria-label="Open Authority Map"
            title="Authority Map & BoQ"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#18181B] text-white transition hover:bg-[#D95D39] dark:bg-[#F4F4F5] dark:text-[#18181B] dark:hover:bg-[#D95D39] dark:hover:text-white"
          >
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
      </section>

      {/* Contextual Glass Alert Banner (only when active) */}
      {(isSyntheticGps || activePoint?.fallback_active) && (
        <div className="spatial-pill flex flex-wrap items-center gap-x-5 gap-y-1 rounded-2xl px-4 py-2 text-xs text-[#78350F] dark:text-[#FDE68A]">
          {isSyntheticGps && (
            <span className="inline-flex items-center gap-1.5 font-medium">
              <Compass className="h-3.5 w-3.5 text-[#B45309] dark:text-[#FCD34D]" />
              Synthetic GPS (OSM Interpolated)
            </span>
          )}
          {activePoint?.fallback_active && (
            <span className="inline-flex items-center gap-1.5 font-medium">
              <AlertTriangle className="h-3.5 w-3.5 text-[#B45309] dark:text-[#FCD34D]" />
              Honest Fallback Active — CV confidence{' '}
              <span className="num-tab font-semibold">
                {(activePoint.cv_confidence * 100).toFixed(0)}%
              </span>
            </span>
          )}
        </div>
      )}

      {/* MAIN BENTO ROW (12 cols, gap-4): Left Video Stage (6) | Right Ring+KPIs+Incident Log (6) */}
      <div className="grid gap-4 lg:grid-cols-12">
        {/* Left: Compact Dashcam Stage (h-[270px]) */}
        <section className="spatial-card flex flex-col overflow-hidden rounded-3xl lg:col-span-6">
          <div className="flex items-center justify-between border-b border-black/[0.06] px-4 py-2 text-xs dark:border-white/10">
            <span className="font-semibold text-[#111315] dark:text-[#F4F4F5]">
              Dashcam Stage {isYouTube ? '(YouTube Sync)' : hasRealVideo ? '(Video)' : '(Replay)'}
            </span>
            <span className="num-tab text-[11px] text-[#4B5563] dark:text-[#A1A1AA]">
              {activePoint ? `${activePoint.lat.toFixed(5)}, ${activePoint.lon.toFixed(5)}` : '—'}
            </span>
          </div>

          {isYouTube ? (
            <div className="h-[314px] w-full bg-[#14161B]">
              <YouTubeSyncPlayer
                url={telemetry.video_url}
                seekTime={ytSeekTarget}
                onTimeUpdate={setCurrentTimeSec}
              />
            </div>
          ) : hasRealVideo ? (
            <video
              key={telemetry.video_url}
              ref={videoRef}
              src={telemetry.video_url}
              controls
              playsInline
              muted
              preload="metadata"
              className="h-[270px] w-full bg-[#14161B] object-contain"
              onTimeUpdate={(e) => setCurrentTimeSec(e.currentTarget.currentTime)}
              onSeeked={(e) => setCurrentTimeSec(e.currentTarget.currentTime)}
              onPlay={() => setIsPlaying(true)}
              onPause={() => setIsPlaying(false)}
            />
          ) : (
            <div className="relative flex h-[270px] w-full flex-col justify-between overflow-hidden bg-[#16171B] p-3.5">
              <svg
                viewBox="0 0 640 360"
                className="pointer-events-none absolute inset-0 h-full w-full"
                preserveAspectRatio="xMidYMid slice"
              >
                <rect width="640" height="170" fill="#23252C" />
                <line x1="0" y1="170" x2="640" y2="170" stroke="#3B3E47" strokeWidth="1" />
                <path
                  d={`M76 360 Q210 245 ${312 + ((activePoint?.curve_radius_m || 400) < 180 ? 52 : 0)} 170 L${344 + ((activePoint?.curve_radius_m || 400) < 180 ? 52 : 0)} 170 Q434 245 572 360 Z`}
                  fill="#0E1014"
                  stroke="#3B3E47"
                  strokeWidth="1.5"
                />
                <path
                  d={`M324 360 Q324 252 ${328 + ((activePoint?.curve_radius_m || 400) < 180 ? 52 : 0)} 170`}
                  fill="none"
                  stroke={activePoint?.risk_level === 'CRITICAL' ? '#D95D39' : '#E4E4E7'}
                  strokeWidth="3"
                  strokeDasharray="16 14"
                />
              </svg>

              <div className="relative z-10 flex items-center justify-between gap-2">
                <span className="num-tab rounded-full bg-black/55 px-2.5 py-0.5 text-[11px] font-medium text-white backdrop-blur">
                  {formatTimeSec(currentTimeSec)} / {formatTimeSec(durationSec)}
                </span>
                {activePoint?.risk_level === 'CRITICAL' && marginInfo?.isOver && (
                  <span className="rounded-full bg-[#C92A2A] px-2.5 py-0.5 text-[11px] font-semibold text-white">
                    {marginInfo.text}
                  </span>
                )}
              </div>

              <div className="relative z-10 flex flex-wrap items-center justify-between gap-2">
                <span className="rounded-full bg-black/55 px-2.5 py-0.5 text-[11px] text-[#F4F4F5] backdrop-blur">
                  {activePoint?.detections?.length
                    ? activePoint.detections.map(formatDetectionLabel).join(' · ')
                    : 'No active hazard detections'}
                </span>
                <span className="num-tab rounded-full bg-black/55 px-2.5 py-0.5 text-[11px] text-[#E4E4E7] backdrop-blur">
                  Radius {activePoint?.curve_radius_m ?? '—'} m
                </span>
              </div>
            </div>
          )}

          {/* Compact Transport Bar (hidden for YouTube since YT provides native controls) */}
          {!isYouTube && (
            <div className="flex items-center gap-2.5 bg-[#141519] px-3.5 py-2 text-white">
              <button
                type="button"
                onClick={togglePlayPause}
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white text-[#111315] transition hover:bg-[#F3F2EE]"
                aria-label={isPlaying ? 'Pause' : 'Play'}
              >
                {isPlaying ? <Pause className="h-3.5 w-3.5 fill-current" /> : <Play className="ml-0.5 h-3.5 w-3.5 fill-current" />}
              </button>
              <button
                type="button"
                onClick={() => {
                  setIsPlaying(false)
                  seekTo(0)
                }}
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-white/20 text-[#E4E4E7] transition hover:bg-white/10"
                aria-label="Reset"
              >
                <RotateCcw className="h-3 w-3" />
              </button>
              <input
                type="range"
                min={0}
                max={durationSec || 1}
                step={1}
                value={Math.min(durationSec || 1, currentTimeSec)}
                onChange={(e) => seekTo(Number(e.target.value))}
                aria-label="Timeline scrubber"
                className="w-full cursor-pointer accent-[#D95D39]"
              />
              <span className="num-tab shrink-0 text-[11px] text-[#D4D4D8]">
                {formatTimeSec(currentTimeSec)} / {formatTimeSec(durationSec)}
              </span>
            </div>
          )}
        </section>

        {/* Right: Compact Score Ring + 4 Tight KPIs + Scrollable Incident Log */}
        <div className="flex flex-col gap-3 lg:col-span-6">
          {/* Top Strip: Ring (w-20 h-20) paired with 4 tight KPI tiles */}
          <div className="spatial-card flex flex-col items-center gap-3 rounded-3xl p-3.5 sm:flex-row">
            <div className="flex shrink-0 flex-col items-center gap-1 px-2">
              <SafetyRing score={telemetry.summary?.safety_score ?? 0} />
              <RiskPill level={activePoint?.risk_level || 'SAFE'} />
            </div>

            <div className="grid w-full flex-1 grid-cols-2 gap-2">
              <div className="rounded-2xl border border-black/[0.06] bg-white/45 p-3 dark:border-white/10 dark:bg-white/[0.05]">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#4B5563] dark:text-[#A1A1AA]">
                  Actual vs V_safe
                </p>
                <div className="num-tab mt-0.5 flex items-baseline gap-1">
                  <span className="text-lg font-bold text-[#111315] dark:text-[#F4F4F5]">
                    {activePoint?.actual_speed_kmh ?? '—'}
                  </span>
                  <span className="text-[11px] text-[#4B5563] dark:text-[#A1A1AA]">
                    / {activePoint?.safe_speed_kmh ?? '—'} km/h
                  </span>
                </div>
                <p className={`mt-0.5 text-[10px] font-semibold ${marginInfo?.colorClass || 'text-[#4B5563]'}`}>
                  {marginInfo ? marginInfo.text : '—'}
                </p>
              </div>

              <div className="rounded-2xl border border-black/[0.06] bg-white/45 p-3 dark:border-white/10 dark:bg-white/[0.05]">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#4B5563] dark:text-[#A1A1AA]">
                  Curve Radius R
                </p>
                <div className="num-tab mt-0.5 text-lg font-bold text-[#111315] dark:text-[#F4F4F5]">
                  {activePoint?.curve_radius_m ?? '—'}{' '}
                  <span className="text-[11px] font-medium text-[#4B5563] dark:text-[#A1A1AA]">m</span>
                </div>
                <p className="num-tab mt-0.5 text-[10px] text-[#4B5563] dark:text-[#A1A1AA]">
                  Posted {activePoint?.posted_speed_kmh ?? '—'} km/h
                </p>
              </div>

              <div className="rounded-2xl border border-black/[0.06] bg-white/45 p-3 dark:border-white/10 dark:bg-white/[0.05]">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#4B5563] dark:text-[#A1A1AA]">
                  Visibility Index
                </p>
                <div className="num-tab mt-0.5 text-lg font-bold text-[#111315] dark:text-[#F4F4F5]">
                  {activePoint?.visibility_score ?? '—'}
                  <span className="text-[11px] font-medium text-[#4B5563] dark:text-[#A1A1AA]"> /100</span>
                </div>
                <p className="num-tab mt-0.5 text-[10px] text-[#4B5563] dark:text-[#A1A1AA]">
                  CV {activePoint ? `${(activePoint.cv_confidence * 100).toFixed(0)}%` : '—'}
                </p>
              </div>

              <div className="rounded-2xl border border-black/[0.06] bg-white/45 p-3 dark:border-white/10 dark:bg-white/[0.05]">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-[#4B5563] dark:text-[#A1A1AA]">
                  Critical / Fallback
                </p>
                <div className="num-tab mt-0.5 flex items-baseline gap-1.5">
                  <span className="text-lg font-bold text-[#C92A2A] dark:text-[#FCA5A5]">
                    {telemetry.summary?.critical_seconds ?? 0}s
                  </span>
                  <span className="text-xs font-semibold text-[#B45309] dark:text-[#FCD34D]">
                    {telemetry.summary?.fallback_triggered_pct ?? 0}%
                  </span>
                </div>
                <p className="mt-0.5 text-[10px] text-[#4B5563] dark:text-[#A1A1AA]">
                  {activePoint?.fallback_active ? 'Fallback active' : 'Vision + physics'}
                </p>
              </div>
            </div>
          </div>

          {/* Bottom Box: Compact Chronological Incident Log (h-[145px] scrollable) */}
          <section className="spatial-card flex flex-1 flex-col overflow-hidden rounded-3xl p-3.5">
            <div className="mb-2 flex items-center justify-between px-0.5">
              <h2 className="text-xs font-bold uppercase tracking-wider text-[#111315] dark:text-[#F4F4F5]">
                Chronological Incident Log ({incidentLog.length})
              </h2>
              <span className="text-[11px] text-[#4B5563] dark:text-[#A1A1AA]">
                Click to seek
              </span>
            </div>

            <div className="grid h-[145px] gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
              {incidentLog.length === 0 ? (
                <p className="text-xs text-[#4B5563] dark:text-[#A1A1AA]">
                  No critical or caution events logged.
                </p>
              ) : (
                incidentLog.map((pt) => {
                  const isActive = activePoint?.t_sec === pt.t_sec
                  const label = pt.detections?.length
                    ? pt.detections.map(formatDetectionLabel).join(', ')
                    : `Curve radius ${pt.curve_radius_m} m`
                  return (
                    <button
                      key={pt.t_sec}
                      type="button"
                      onClick={() => seekTo(pt.t_sec)}
                      className={`flex flex-col justify-between rounded-xl border px-3 py-2 text-left transition ${
                        isActive
                          ? 'border-[#D95D39] bg-[#D95D39]/14'
                          : 'border-black/[0.06] bg-white/45 hover:border-[#D95D39]/50 dark:border-white/10 dark:bg-white/[0.04] dark:hover:bg-white/[0.08]'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[10px]">
                        <span className="num-tab font-semibold text-[#111315] dark:text-[#F4F4F5]">
                          {formatTimeSec(pt.t_sec)}
                        </span>
                        <span
                          className={`font-semibold ${
                            pt.risk_level === 'CRITICAL'
                              ? 'text-[#C92A2A] dark:text-[#FCA5A5]'
                              : 'text-[#B45309] dark:text-[#FCD34D]'
                          }`}
                        >
                          {pt.risk_level === 'CRITICAL' ? 'Critical' : 'Caution'}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-[11px] font-semibold text-[#111315] dark:text-[#F4F4F5]">
                        {label}
                      </p>
                      <p className="num-tab mt-0.5 text-[10px] text-[#4B5563] dark:text-[#A1A1AA]">
                        {pt.actual_speed_kmh} km/h (V_safe {pt.safe_speed_kmh})
                      </p>
                    </button>
                  )
                })
              )}
            </div>
          </section>
        </div>
      </div>

      {/* BOTTOM: Full-Width Speed Envelope Chart (h-[195px], p-4) */}
      <section className="spatial-card rounded-3xl p-4">
        <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
          <div className="flex flex-wrap items-baseline gap-2.5">
            <h2 className="text-sm font-bold text-[#111315] dark:text-[#F4F4F5]">
              Speed Envelope Trend
            </h2>
            <p className="text-[11px] text-[#4B5563] dark:text-[#A1A1AA]">
              Click anywhere on the curve to sync video & telemetry.
            </p>
          </div>
          <div className="num-tab flex items-center gap-4 text-xs text-[#4B5563] dark:text-[#A1A1AA]">
            <span>
              Actual{' '}
              <strong className="text-[#D95D39]">
                {telemetry.summary?.avg_actual_speed_kmh} km/h
              </strong>
            </span>
            <span>
              V_safe{' '}
              <strong className="text-[#15803D] dark:text-[#4ADE80]">
                {telemetry.summary?.avg_safe_speed_kmh} km/h
              </strong>
            </span>
          </div>
        </div>

        <div className="h-[195px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart
              data={timeline}
              onClick={handleChartClick}
              margin={{ top: 8, right: 14, left: -14, bottom: 2 }}
            >
              <defs>
                <linearGradient id="actualGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#D95D39" stopOpacity={0.36} />
                  <stop offset="95%" stopColor="#D95D39" stopOpacity={0.0} />
                </linearGradient>
                <linearGradient id="safeGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor={isDark ? '#4ADE80' : '#15803D'} stopOpacity={0.26} />
                  <stop offset="95%" stopColor={isDark ? '#4ADE80' : '#15803D'} stopOpacity={0.0} />
                </linearGradient>
              </defs>
              <CartesianGrid
                stroke={isDark ? 'rgba(255,255,255,0.08)' : 'rgba(17,19,21,0.09)'}
                strokeDasharray="3 3"
              />
              <XAxis
                dataKey="t_sec"
                stroke={isDark ? '#52525B' : '#9CA3AF'}
                tick={{ fill: isDark ? '#A1A1AA' : '#374151', fontSize: 10 }}
                tickFormatter={(v) => formatTimeSec(v)}
              />
              <YAxis
                stroke={isDark ? '#52525B' : '#9CA3AF'}
                tick={{ fill: isDark ? '#A1A1AA' : '#374151', fontSize: 10 }}
                domain={[0, 'auto']}
              />
              <Tooltip content={<CustomChartTooltip />} />
              <Legend wrapperStyle={{ fontSize: 11, color: isDark ? '#D4D4D8' : '#374151' }} />

              {criticalIntervals.map((interval) => (
                <ReferenceArea
                  key={`${interval.start}-${interval.end}`}
                  x1={interval.start}
                  x2={interval.end}
                  fill={isDark ? '#DC2626' : '#FEE2E2'}
                  fillOpacity={isDark ? 0.16 : 0.65}
                  strokeOpacity={0}
                />
              ))}

              <Area
                type="monotone"
                dataKey="actual_speed_kmh"
                name="Actual Speed (km/h)"
                stroke="#D95D39"
                strokeWidth={2.25}
                fill="url(#actualGrad)"
                isAnimationActive={false}
              />
              <Area
                type="monotone"
                dataKey="safe_speed_kmh"
                name="V_safe IRC-73 (km/h)"
                stroke={isDark ? '#4ADE80' : '#15803D'}
                strokeWidth={2}
                fill="url(#safeGrad)"
                isAnimationActive={false}
              />
              <Line
                type="stepAfter"
                dataKey="posted_speed_kmh"
                name="Posted Limit (km/h)"
                stroke={isDark ? '#A1A1AA' : '#52525B'}
                strokeWidth={1.5}
                strokeDasharray="6 4"
                dot={false}
                isAnimationActive={false}
              />

              {activePoint && (
                <ReferenceLine
                  x={activePoint.t_sec}
                  stroke={isDark ? '#F4F4F5' : '#18181B'}
                  strokeWidth={2}
                  label={{
                    value: formatTimeSec(activePoint.t_sec),
                    position: 'top',
                    fill: isDark ? '#F4F4F5' : '#18181B',
                    fontSize: 10,
                    fontWeight: 600,
                  }}
                />
              )}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  )
}
