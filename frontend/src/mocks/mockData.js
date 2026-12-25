// Pure geometric road scene SVGs (no baked-in text to prevent overlap/clipping)
function makeRoadSceneSvg({ condition, curveHint = 'right', isAlert = false }) {
  const palettes = {
    day_rural: {
      skyTop: '#DDE5E9',
      skyBottom: '#EEF1EE',
      hillBack: '#C2CCC6',
      hillFront: '#9BA89E',
      ground: '#D6D8D0',
      road: '#2B2C2E',
      shoulder: '#B9BBB2',
      dash: '#F4F4F0',
      edge: '#E2E2DE',
    },
    night_glare: {
      skyTop: '#18181B',
      skyBottom: '#2B2C32',
      hillBack: '#1F2024',
      hillFront: '#141416',
      ground: '#1A1A1D',
      road: '#0E0E10',
      shoulder: '#2E2E33',
      dash: '#D97706',
      edge: '#63635E',
    },
    rain_low_vis: {
      skyTop: '#B9C0C5',
      skyBottom: '#D6DBDE',
      hillBack: '#8E969C',
      hillFront: '#6E777E',
      ground: '#9AA1A6',
      road: '#25282B',
      shoulder: '#7C8388',
      dash: '#E5E7EB',
      edge: '#CBD0D4',
    },
  }
  const p = palettes[condition] || palettes.day_rural
  const curveX = curveHint === 'left' ? 148 : curveHint === 'right' ? 332 : 240
  const rain =
    condition === 'rain_low_vis'
      ? Array.from({ length: 22 }, (_, i) => {
          const x = (i * 25) % 480
          const y = (i * 19) % 180
          return `<line x1="${x}" y1="${y}" x2="${x - 7}" y2="${y + 20}" stroke="#F8FAFC" stroke-opacity="0.35" stroke-width="1"/>`
        }).join('')
      : ''
  const glare =
    condition === 'night_glare'
      ? `<circle cx="290" cy="126" r="34" fill="#FDE68A" fill-opacity="0.18"/>
         <circle cx="290" cy="126" r="12" fill="#FEF3C7" fill-opacity="0.65"/>
         <circle cx="316" cy="127" r="24" fill="#FDE68A" fill-opacity="0.15"/>
         <circle cx="316" cy="127" r="7" fill="#FFFFFF" fill-opacity="0.8"/>`
      : ''
  const chevron =
    isAlert
      ? `<polygon points="${curveHint === 'left' ? '106,154 118,144 118,164' : '374,154 362,144 362,164'}" fill="#D9480F"/>
         <rect x="${curveHint === 'left' ? '96' : '358'}" y="142" width="28" height="24" rx="2" fill="none" stroke="#FFFFFF" stroke-width="1.5"/>`
      : ''

  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 480 260" preserveAspectRatio="xMidYMid slice">
    <defs>
      <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="${p.skyTop}"/>
        <stop offset="100%" stop-color="${p.skyBottom}"/>
      </linearGradient>
    </defs>
    <rect width="480" height="130" fill="url(#sky)"/>
    <path d="M0 130 Q100 76 230 116 Q350 70 480 114 L480 130 Z" fill="${p.hillBack}"/>
    <path d="M0 130 Q140 94 270 124 Q390 88 480 126 L480 130 Z" fill="${p.hillFront}"/>
    <rect y="130" width="480" height="130" fill="${p.ground}"/>
    <path d="M62 260 Q168 176 ${curveX - 36} 130 L${curveX + 36} 130 Q312 176 426 260 Z" fill="${p.shoulder}"/>
    <path d="M84 260 Q176 178 ${curveX - 24} 130 L${curveX + 24} 130 Q304 178 404 260 Z" fill="${p.road}"/>
    <path d="M244 260 Q242 186 ${curveX} 130" fill="none" stroke="${p.dash}" stroke-width="3" stroke-dasharray="14 14"/>
    <path d="M96 260 Q182 180 ${curveX - 20} 130" fill="none" stroke="${p.edge}" stroke-width="1.5" stroke-opacity="0.7"/>
    <path d="M392 260 Q298 180 ${curveX + 20} 130" fill="none" stroke="${p.edge}" stroke-width="1.5" stroke-opacity="0.7"/>
    ${glare}
    ${rain}
    ${chevron}
    ${isAlert ? '<rect x="0" y="0" width="480" height="4" fill="#C92A2A"/>' : ''}
  </svg>`

  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}

export const MOCK_CORRIDORS = [
  {
    corridor_id: 'corr_satara_rural',
    name: 'Karad–Satara Rural Village Corridor (70mai)',
    start_lat: 17.2442,
    start_lon: 74.0419,
    end_lat: 17.23958,
    end_lon: 74.0424,
    polyline: [
      [17.2442, 74.0419],
      [17.2436, 74.0421],
      [17.24315, 74.04215],
      [17.24282, 74.0422],
      [17.24245, 74.04233],
      [17.24157, 74.04288],
      [17.2407, 74.04287],
      [17.23958, 74.0424],
    ],
  },
  {
    corridor_id: 'corr-ecr-mamalla',
    name: 'ECR Mahabalipuram–Pondicherry (KM 62–66)',
    start_lat: 12.6172,
    start_lon: 80.1927,
    end_lat: 12.5818,
    end_lon: 80.1684,
    polyline: [
      [12.6172, 80.1927],
      [12.6134, 80.1901],
      [12.6091, 80.1872],
      [12.6048, 80.1844],
      [12.6004, 80.1819],
      [12.5961, 80.1786],
      [12.5924, 80.1755],
      [12.5887, 80.1723],
      [12.5852, 80.1701],
      [12.5818, 80.1684],
    ],
  },
  {
    corridor_id: 'corr-nh44-kanchi',
    name: 'NH-44 Kanchipuram–Vellore Bypass (KM 18–23)',
    start_lat: 12.8342,
    start_lon: 79.7036,
    end_lat: 12.8619,
    end_lon: 79.6602,
    polyline: [
      [12.8342, 79.7036],
      [12.8371, 79.6989],
      [12.8404, 79.6942],
      [12.8439, 79.6897],
      [12.8468, 79.6851],
      [12.8495, 79.6798],
      [12.8529, 79.6742],
      [12.8561, 79.6689],
      [12.8594, 79.6644],
      [12.8619, 79.6602],
    ],
  },
]

function interpolatePolyline(polyline, count) {
  const out = []
  const segCount = polyline.length - 1
  for (let i = 0; i < count; i++) {
    const f = (i / Math.max(1, count - 1)) * segCount
    const idx = Math.min(segCount - 1, Math.floor(f))
    const local = f - idx
    const [lat1, lon1] = polyline[idx]
    const [lat2, lon2] = polyline[idx + 1]
    out.push([
      Number((lat1 + (lat2 - lat1) * local).toFixed(6)),
      Number((lon1 + (lon2 - lon1) * local).toFixed(6)),
    ])
  }
  return out
}

function buildTimeline({
  polyline,
  condition,
  durationSec,
  stepSec = 2,
  basePosted = 80,
  baseActual = 72,
  isWet = false,
}) {
  const count = Math.floor(durationSec / stepSec) + 1
  const coords = interpolatePolyline(polyline, count)
  const timeline = []

  for (let i = 0; i < count; i++) {
    const t = i * stepSec
    const [lat, lon] = coords[i]
    const ratio = i / Math.max(1, count - 1)

    let curveRadius = 420 + Math.round(Math.sin(i * 0.45) * 90)
    let posted = basePosted
    let actual = baseActual + Math.round(Math.sin(i * 0.35) * 6)
    let visibility = condition === 'day_rural' ? 92 : condition === 'night_glare' ? 54 : 38
    let cvConfidence = condition === 'day_rural' ? 0.91 : condition === 'night_glare' ? 0.62 : 0.48
    let detections = []

    if (ratio >= 0.22 && ratio <= 0.36) {
      curveRadius = condition === 'day_rural' ? 115 : condition === 'night_glare' ? 95 : 130
      posted = 60
      actual = condition === 'day_rural' ? 79 : condition === 'night_glare' ? 74 : 68
      detections = ['sharp_curve_ahead', 'missing_chevron_board']
    }

    if (ratio >= 0.58 && ratio <= 0.72) {
      curveRadius = condition === 'rain_low_vis' ? 150 : 185
      posted = 50
      actual = condition === 'day_rural' ? 66 : condition === 'night_glare' ? 69 : 61
      visibility = condition === 'day_rural' ? 64 : condition === 'night_glare' ? 31 : 24
      cvConfidence = condition === 'day_rural' ? 0.78 : condition === 'night_glare' ? 0.34 : 0.26
      detections =
        condition === 'night_glare'
          ? ['oncoming_highbeam_glare', 'unmarked_pedestrian']
          : condition === 'rain_low_vis'
            ? ['standing_water_hydroplane', 'obscured_lane_marking']
            : ['vru_crossing_zone', 'faded_zebra_marking']
    }

    if (ratio >= 0.82 && ratio <= 0.88) {
      curveRadius = 170
      actual = baseActual + 4
      detections = ['shoulder_drop_off']
    }

    if (isWet) {
      visibility = Math.max(18, visibility - 14)
      cvConfidence = Number(Math.max(0.2, cvConfidence - 0.12).toFixed(2))
    }

    const friction = isWet || condition === 'rain_low_vis' ? 0.26 : condition === 'night_glare' ? 0.31 : 0.36
    const vCurve = Math.sqrt(127 * curveRadius * (0.07 + friction))
    const visFactor = Math.min(1, Math.max(0.55, visibility / 85))
    const safeSpeed = Math.round(Math.min(posted + 5, Math.max(28, vCurve * visFactor * 0.82)))
    const fallbackActive = cvConfidence < 0.45

    let riskLevel = 'SAFE'
    if (actual - safeSpeed >= 12) {
      riskLevel = 'CRITICAL'
    } else if (actual - safeSpeed >= 3 || fallbackActive) {
      riskLevel = 'CAUTION'
    }

    timeline.push({
      t_sec: t,
      lat,
      lon,
      actual_speed_kmh: Math.round(actual),
      posted_speed_kmh: posted,
      safe_speed_kmh: safeSpeed,
      curve_radius_m: Math.round(curveRadius),
      visibility_score: Math.round(visibility),
      condition,
      cv_confidence: Number(cvConfidence.toFixed(2)),
      fallback_active: fallbackActive,
      detections,
      risk_level: riskLevel,
    })
  }

  return timeline
}

function summarizeTimeline(timeline, distanceKm) {
  const durationSec = timeline[timeline.length - 1]?.t_sec || 0
  const avgActual =
    timeline.reduce((sum, pt) => sum + pt.actual_speed_kmh, 0) / Math.max(1, timeline.length)
  const avgSafe =
    timeline.reduce((sum, pt) => sum + pt.safe_speed_kmh, 0) / Math.max(1, timeline.length)
  const stepSec = timeline.length > 1 ? timeline[1].t_sec - timeline[0].t_sec : 2
  const criticalCount = timeline.filter((pt) => pt.risk_level === 'CRITICAL').length
  const fallbackCount = timeline.filter((pt) => pt.fallback_active).length
  const criticalSeconds = criticalCount * stepSec
  const fallbackPct = Number(((fallbackCount / Math.max(1, timeline.length)) * 100).toFixed(1))

  const penalty = criticalCount * 2.4 + timeline.filter((pt) => pt.risk_level === 'CAUTION').length * 0.7
  const safetyScore = Math.max(28, Math.min(98, Math.round(96 - penalty)))

  return {
    distance_km: Number(distanceKm.toFixed(2)),
    duration_sec: durationSec,
    avg_actual_speed_kmh: Number(avgActual.toFixed(1)),
    avg_safe_speed_kmh: Number(avgSafe.toFixed(1)),
    critical_seconds: criticalSeconds,
    safety_score: safetyScore,
    fallback_triggered_pct: fallbackPct,
  }
}

function buildSegments(timeline) {
  const segments = []
  for (let i = 0; i < timeline.length - 1; i++) {
    const a = timeline[i]
    const b = timeline[i + 1]
    segments.push({
      coords: [
        [a.lat, a.lon],
        [b.lat, b.lon],
      ],
      risk_level: a.risk_level,
      t_sec: a.t_sec,
    })
  }
  return segments
}

export const MOCK_PRESETS = [
  {
    job_id: 'preset_satara_rural',
    title: 'Satara Rural Village Corridor (70mai Real Feed)',
    condition: 'day_rural',
    distance_km: 0.9,
    duration_sec: 99,
    gps_source: 'real',
    video_url: 'https://www.youtube.com/watch?v=oLV3XBCI_sQ',
    thumbnail_url: makeRoadSceneSvg({ condition: 'day_rural', curveHint: 'right' }),
  },
  {
    job_id: 'preset-ecr-night',
    title: 'ECR Mahabalipuram–Pondicherry',
    condition: 'night_glare',
    distance_km: 4.8,
    duration_sec: 120,
    gps_source: 'real',
    thumbnail_url: makeRoadSceneSvg({ condition: 'night_glare', curveHint: 'left' }),
  },
  {
    job_id: 'preset-nh44-rain',
    title: 'NH-44 Kanchipuram–Vellore Bypass',
    condition: 'rain_low_vis',
    distance_km: 6.1,
    duration_sec: 120,
    gps_source: 'interpolated',
    thumbnail_url: makeRoadSceneSvg({ condition: 'rain_low_vis', curveHint: 'right' }),
  },
]

export const MOCK_BENCHMARKS = [
  {
    condition: 'day_rural',
    sign_recall_pct: 93.4,
    vru_precision_pct: 91.2,
    avg_cv_confidence: 0.89,
    fallback_rate_pct: 2.8,
    failure_mode: 'Tree-canopy occlusion on faded IRC-67 speed limit boards',
  },
  {
    condition: 'night_glare',
    sign_recall_pct: 68.5,
    vru_precision_pct: 61.9,
    avg_cv_confidence: 0.54,
    fallback_rate_pct: 31.4,
    failure_mode: 'Oncoming LED high-beam blooming saturating detector ROI',
  },
  {
    condition: 'rain_low_vis',
    sign_recall_pct: 59.2,
    vru_precision_pct: 54.6,
    avg_cv_confidence: 0.43,
    fallback_rate_pct: 42.7,
    failure_mode: 'Wiper streak + spray scatter hiding lane markings & VRUs',
  },
]

function buildAuditBundle({
  job_id,
  title,
  condition,
  corridor,
  gps_source,
  synthetic_gps_fallback,
  is_wet_or_low_vis,
  distance_km,
  duration_sec,
  video_url = null,
  basePosted = 80,
  baseActual = 72,
}) {
  const timeline = buildTimeline({
    polyline: corridor.polyline,
    condition,
    durationSec: duration_sec,
    stepSec: 2,
    basePosted,
    baseActual,
    isWet: is_wet_or_low_vis,
  })
  const summary = summarizeTimeline(timeline, distance_km)
  const segments = buildSegments(timeline)

  const pt1 = timeline[Math.floor(timeline.length * 0.28)]
  const pt2 = timeline[Math.floor(timeline.length * 0.65)]
  const pt3 = timeline[Math.floor(timeline.length * 0.85)]

  const blackspots = [
    {
      blackspot_id: `${job_id.slice(0, 8).toUpperCase()}-BS1`,
      lat: pt1.lat,
      lon: pt1.lon,
      start_sec: Math.max(0, pt1.t_sec - 8),
      end_sec: Math.min(duration_sec, pt1.t_sec + 8),
      peak_excess_kmh: Math.max(12, pt1.actual_speed_kmh - pt1.safe_speed_kmh + 4),
      primary_cause: 'Unmarked Tight Horizontal Curve (R < 130m)',
      severity: 'CRITICAL',
      description: `Actual speed (${pt1.actual_speed_kmh} km/h) sharply exceeds IRC-73/SSD safe speed (${pt1.safe_speed_kmh} km/h) with missing chevron delineation.`,
      snapshot_url: makeRoadSceneSvg({ condition, curveHint: 'right', isAlert: true }),
    },
    {
      blackspot_id: `${job_id.slice(0, 8).toUpperCase()}-BS2`,
      lat: pt2.lat,
      lon: pt2.lon,
      start_sec: Math.max(0, pt2.t_sec - 6),
      end_sec: Math.min(duration_sec, pt2.t_sec + 10),
      peak_excess_kmh: Math.max(14, pt2.actual_speed_kmh - pt2.safe_speed_kmh + 6),
      primary_cause:
        condition === 'night_glare'
          ? 'High-Beam Glare & Unlit VRU Conflict'
          : condition === 'rain_low_vis'
            ? 'Low SSD Visibility & Hydroplaning Zone'
            : 'Uncontrolled VRU Crossing & Faded Markings',
      severity: 'CRITICAL',
      description:
        condition === 'night_glare'
          ? 'Opposite-lane high-beam glare drops visibility score below 35, masking pedestrian movement on shoulder.'
          : condition === 'rain_low_vis'
            ? 'Wet friction (f=0.26) combined with spray reduces stopping sight distance below operating speed envelope.'
            : 'High pedestrian conflict point lacking transverse rumble strips and retro-reflective zebra crossings.',
      snapshot_url: makeRoadSceneSvg({ condition, curveHint: 'left', isAlert: true }),
    },
    {
      blackspot_id: `${job_id.slice(0, 8).toUpperCase()}-BS3`,
      lat: pt3.lat,
      lon: pt3.lon,
      start_sec: Math.max(0, pt3.t_sec - 4),
      end_sec: Math.min(duration_sec, pt3.t_sec + 4),
      peak_excess_kmh: Math.max(6, pt3.actual_speed_kmh - pt3.safe_speed_kmh),
      primary_cause: 'Paved Shoulder Drop-off & Edge Line Fade',
      severity: 'HIGH',
      description: 'Lateral deviation risk along minor bend; insufficient edge delineation during peak traffic.',
      snapshot_url: makeRoadSceneSvg({ condition, curveHint: 'center', isAlert: false }),
    },
  ]

  const items = [
    {
      blackspot_id: blackspots[0].blackspot_id,
      cause: blackspots[0].primary_cause,
      recommended_fix: 'Install IRC-67 Chevron Alignment Boards (6 units) + W-Beam Metal Crash Barrier (120m)',
      unit_cost_inr: 465000,
      priority: 'P1 — Immediate',
      expected_impact: '32–40% run-off-road crash reduction',
    },
    {
      blackspot_id: blackspots[0].blackspot_id,
      cause: 'Excessive Approach Speed into Curve',
      recommended_fix: 'Thermoplastic Transverse Bar Markings (Rumble Strips) + Retro-reflective Speed Limit 40 km/h Signage',
      unit_cost_inr: 118000,
      priority: 'P1 — Immediate',
      expected_impact: '8–12 km/h mean approach speed drop',
    },
    {
      blackspot_id: blackspots[1].blackspot_id,
      cause: blackspots[1].primary_cause,
      recommended_fix:
        condition === 'night_glare'
          ? 'Median Anti-Glare Screens (200m) + Solar LED Raised Pavement Markers & High-Mast Lighting'
          : condition === 'rain_low_vis'
            ? 'Cross-slope Drainage Resurfacing + High-Friction Surface Treatment & All-Weather Solar Cat-Eyes'
            : 'Tabletop Pedestrian Crossing + Solar Flashing Warning Blinkers (2 units) & IRC-35 Markings',
      unit_cost_inr: condition === 'rain_low_vis' ? 680000 : condition === 'night_glare' ? 540000 : 295000,
      priority: 'P1 — Immediate',
      expected_impact: condition === 'rain_low_vis' ? '35% wet-skid crash reduction' : '28–36% VRU fatality risk reduction',
    },
    {
      blackspot_id: blackspots[2].blackspot_id,
      cause: blackspots[2].primary_cause,
      recommended_fix: 'Earthen Shoulder Re-grading (350m) + Continuous Edge Line Repainting & Solar Delineators',
      unit_cost_inr: 185000,
      priority: 'P2 — 30 Days',
      expected_impact: '18–22% lateral run-off reduction',
    },
  ]

  const totalCost = items.reduce((acc, item) => acc + item.unit_cost_inr, 0)
  const midPoint = timeline[Math.floor(timeline.length / 2)]

  return {
    telemetry: {
      job_id,
      title,
      video_url,
      gps_source,
      synthetic_gps_fallback,
      is_wet_or_low_vis,
      summary,
      timeline,
    },
    map: {
      job_id,
      center: [midPoint.lat, midPoint.lon],
      segments,
      blackspots,
    },
    interventions: {
      job_id,
      total_estimated_cost_inr: totalCost,
      items,
    },
  }
}

const SATARA_ANCHORS = [
  { t: 0, lat: 17.2442, lon: 74.0419, speed: 44 },
  { t: 33, lat: 17.24384, lon: 74.04202, speed: 45 },
  { t: 52, lat: 17.2436, lon: 74.0421, speed: 38 },
  { t: 59, lat: 17.24315, lon: 74.04215, speed: 34 },
  { t: 62, lat: 17.24282, lon: 74.0422, speed: 40 },
  { t: 68, lat: 17.24245, lon: 74.04233, speed: 28 },
  { t: 80, lat: 17.24157, lon: 74.04288, speed: 41 },
  { t: 88, lat: 17.2407, lon: 74.04287, speed: 49 },
  { t: 97, lat: 17.2397, lon: 74.04246, speed: 45 },
  { t: 99, lat: 17.23958, lon: 74.0424, speed: 42 },
]

function lerpSataraAnchor(t) {
  for (let i = 0; i < SATARA_ANCHORS.length - 1; i++) {
    const a = SATARA_ANCHORS[i]
    const b = SATARA_ANCHORS[i + 1]
    if (t >= a.t && t <= b.t) {
      const f = b.t === a.t ? 0 : (t - a.t) / (b.t - a.t)
      return {
        lat: Number((a.lat + (b.lat - a.lat) * f).toFixed(6)),
        lon: Number((a.lon + (b.lon - a.lon) * f).toFixed(6)),
        speed: Math.round(a.speed + (b.speed - a.speed) * f),
      }
    }
  }
  const last = SATARA_ANCHORS[SATARA_ANCHORS.length - 1]
  return { lat: last.lat, lon: last.lon, speed: last.speed }
}

function buildSataraRealAuditBundle() {
  const timeline = []
  for (let t = 0; t <= 99; t++) {
    const pos = lerpSataraAnchor(t)
    let actual = pos.speed
    let posted = t < 51 ? 50 : 30
    let safeSpeed = t < 51 ? 46 : 36
    let curveRadius = 260
    let visibility = 86
    let cvConfidence = 0.89
    let detections = []
    let riskLevel = 'SAFE'

    if (t >= 32 && t <= 35) {
      actual = 45
      safeSpeed = 35
      curveRadius = 190
      visibility = 76
      detections = ['pedestrian_crossing', 'highway_turnoff']
      riskLevel = 'CAUTION'
    } else if (t >= 51 && t <= 53) {
      actual = 38
      posted = 30
      safeSpeed = 30
      curveRadius = 140
      visibility = 72
      detections = ['unmarked_village_arch_turnoff']
      riskLevel = 'CAUTION'
    } else if (t >= 61 && t <= 63) {
      actual = 40
      posted = 30
      safeSpeed = 25
      curveRadius = 120
      visibility = 68
      cvConfidence = 0.82
      detections = ['pedestrian_on_narrow_shoulder']
      riskLevel = 'CRITICAL'
    } else if (t >= 66 && t <= 70) {
      actual = t === 68 ? 29 : 27
      posted = 30
      safeSpeed = 22
      curveRadius = 65
      visibility = 54
      cvConfidence = 0.71
      detections = ['blind_tree_covered_curve', 'missing_chevron_board']
      riskLevel = 'CRITICAL'
    } else if (t >= 79 && t <= 89) {
      actual = t >= 87 ? 49 : t >= 84 ? 48 : 41
      posted = 30
      safeSpeed = 28
      curveRadius = 110
      visibility = 60
      cvConfidence = 0.74
      detections = ['oncoming_two_wheeler', 'pedestrians_undivided_single_lane']
      riskLevel = 'CRITICAL'
    } else if (t >= 96 && t <= 98) {
      actual = 45
      posted = 30
      safeSpeed = 30
      curveRadius = 155
      visibility = 70
      detections = ['parked_vehicle_bottleneck']
      riskLevel = 'CAUTION'
    }

    timeline.push({
      t_sec: t,
      lat: pos.lat,
      lon: pos.lon,
      actual_speed_kmh: actual,
      posted_speed_kmh: posted,
      safe_speed_kmh: safeSpeed,
      curve_radius_m: curveRadius,
      visibility_score: visibility,
      condition: 'day_rural',
      cv_confidence: cvConfidence,
      fallback_active: cvConfidence < 0.45,
      detections,
      risk_level: riskLevel,
    })
  }

  const criticalCount = timeline.filter((pt) => pt.risk_level === 'CRITICAL').length
  const cautionCount = timeline.filter((pt) => pt.risk_level === 'CAUTION').length
  const avgActual = timeline.reduce((s, p) => s + p.actual_speed_kmh, 0) / timeline.length
  const avgSafe = timeline.reduce((s, p) => s + p.safe_speed_kmh, 0) / timeline.length
  const safetyScore = Math.max(28, Math.min(96, Math.round(96 - criticalCount * 1.9 - cautionCount * 0.6)))

  const segments = buildSegments(timeline)

  const blackspots = [
    {
      blackspot_id: 'bs_01',
      lat: 17.24245,
      lon: 74.04233,
      start_sec: 66,
      end_sec: 70,
      peak_excess_kmh: 7,
      primary_cause: 'BLIND_CURVE_MISSING_CHEVRON',
      severity: 'CRITICAL',
      description: 'Sharp blind right curve (R=65m) beside tin shed under tree shade with zero chevron delineation.',
      snapshot_url: makeRoadSceneSvg({ condition: 'day_rural', curveHint: 'right', isAlert: true }),
    },
    {
      blackspot_id: 'bs_02',
      lat: 17.2407,
      lon: 74.04287,
      start_sec: 79,
      end_sec: 89,
      peak_excess_kmh: 21,
      primary_cause: 'VRU_SINGLE_LANE_CONFLICT',
      severity: 'CRITICAL',
      description: 'Oncoming two-wheeler and pedestrians sharing undivided single lane under dense canopy (49 vs V_safe 28 km/h).',
      snapshot_url: makeRoadSceneSvg({ condition: 'day_rural', curveHint: 'left', isAlert: true }),
    },
    {
      blackspot_id: 'bs_03',
      lat: 17.2436,
      lon: 74.0421,
      start_sec: 51,
      end_sec: 53,
      peak_excess_kmh: 8,
      primary_cause: 'UNMARKED_HIGHWAY_VILLAGE_ENTRY',
      severity: 'HIGH',
      description: 'Unmarked village arch turnoff off highway without speed transition signage or bar markings.',
      snapshot_url: makeRoadSceneSvg({ condition: 'day_rural', curveHint: 'center', isAlert: false }),
    },
  ]

  const items = [
    {
      blackspot_id: 'bs_01',
      cause: 'Blind Right Curve (R=65m), Missing Chevron Signage',
      recommended_fix: 'Retro-reflective Chevron Boards (x3) + Convex Mirror',
      unit_cost_inr: 28500,
      priority: 'P1 — Immediate',
      expected_impact: '35–42% blind-curve conflict reduction',
    },
    {
      blackspot_id: 'bs_02',
      cause: 'Undivided Single-Lane VRU & Two-Wheeler Conflict',
      recommended_fix: 'Solar Blinker + Pedestrian Shoulder Markings + Rumble Strips',
      unit_cost_inr: 24000,
      priority: 'P1 — Immediate',
      expected_impact: '28–36% VRU severity reduction',
    },
    {
      blackspot_id: 'bs_03',
      cause: 'Unmarked Highway-to-Village Arch Entry',
      recommended_fix: '30 km/h Village Entry Signage + Thermoplastic Bar Markings',
      unit_cost_inr: 16000,
      priority: 'P2 — 30 Days',
      expected_impact: '8–10 km/h entry speed calming',
    },
  ]

  const totalCost = items.reduce((s, item) => s + item.unit_cost_inr, 0)

  return {
    telemetry: {
      job_id: 'preset_satara_rural',
      title: 'Satara Rural Village Corridor (70mai Real Feed)',
      video_url: 'https://www.youtube.com/watch?v=oLV3XBCI_sQ',
      gps_source: 'real',
      synthetic_gps_fallback: false,
      is_wet_or_low_vis: false,
      summary: {
        distance_km: 0.9,
        duration_sec: 99,
        avg_actual_speed_kmh: Number(avgActual.toFixed(1)),
        avg_safe_speed_kmh: Number(avgSafe.toFixed(1)),
        critical_seconds: criticalCount,
        safety_score: safetyScore,
        fallback_triggered_pct: 0,
      },
      timeline,
    },
    map: {
      job_id: 'preset_satara_rural',
      center: [17.2418, 74.0425],
      segments,
      blackspots,
    },
    interventions: {
      job_id: 'preset_satara_rural',
      total_estimated_cost_inr: totalCost,
      items,
    },
  }
}

export const MOCK_AUDITS = {
  preset_satara_rural: buildSataraRealAuditBundle(),
  'preset-ecr-night': buildAuditBundle({
    job_id: 'preset-ecr-night',
    title: 'ECR Mahabalipuram–Pondicherry',
    condition: 'night_glare',
    corridor: MOCK_CORRIDORS[1],
    gps_source: 'real',
    synthetic_gps_fallback: false,
    is_wet_or_low_vis: false,
    distance_km: 4.8,
    duration_sec: 120,
    basePosted: 70,
    baseActual: 66,
  }),
  'preset-nh44-rain': buildAuditBundle({
    job_id: 'preset-nh44-rain',
    title: 'NH-44 Kanchipuram–Vellore Bypass',
    condition: 'rain_low_vis',
    corridor: MOCK_CORRIDORS[2],
    gps_source: 'interpolated',
    synthetic_gps_fallback: true,
    is_wet_or_low_vis: true,
    distance_km: 6.1,
    duration_sec: 120,
    basePosted: 80,
    baseActual: 64,
  }),
}

const mockJobState = new Map()

export function createMockUploadJob(formData) {
  const title = formData.get('title') || 'Custom Corridor Audit'
  const hasGpsFile = Boolean(formData.get('gps_file'))
  const corridorId = formData.get('corridor_id') || MOCK_CORRIDORS[0].corridor_id
  const assumedSpeed = Number(formData.get('assumed_speed_kmh') || 65)
  const isWet = String(formData.get('is_wet_or_low_vis')) === 'true'
  const videoFile = formData.get('video')
  const externalVideoUrl = String(formData.get('video_url') || '').trim()

  const corridor = MOCK_CORRIDORS.find((c) => c.corridor_id === corridorId) || MOCK_CORRIDORS[0]
  const jobId = `audit-${Date.now().toString(36)}`
  const objectUrl =
    externalVideoUrl ||
    (videoFile && typeof URL !== 'undefined' && typeof URL.createObjectURL === 'function'
      ? URL.createObjectURL(videoFile)
      : null)

  const bundle = buildAuditBundle({
    job_id: jobId,
    title: String(title),
    condition: isWet ? 'rain_low_vis' : 'day_rural',
    corridor,
    gps_source: hasGpsFile ? 'real' : 'interpolated',
    synthetic_gps_fallback: !hasGpsFile,
    is_wet_or_low_vis: isWet,
    distance_km: 4.5,
    duration_sec: 90,
    video_url: objectUrl,
    basePosted: isWet ? 70 : 80,
    baseActual: assumedSpeed,
  })

  MOCK_AUDITS[jobId] = bundle
  mockJobState.set(jobId, { createdAt: Date.now(), polls: 0 })

  return {
    job_id: jobId,
    status: 'queued',
    progress: 12,
  }
}

export function getMockJobStatus(jobId) {
  const state = mockJobState.get(jobId)
  if (!state) {
    if (MOCK_AUDITS[jobId]) {
      return {
        job_id: jobId,
        status: 'completed',
        progress: 100,
        current_step: 'Audit bundle ready',
        error: null,
      }
    }
    return {
      job_id: jobId,
      status: 'failed',
      progress: 0,
      current_step: 'Not found',
      error: `Audit job ${jobId} not found`,
    }
  }

  state.polls += 1
  if (state.polls === 1) {
    return {
      job_id: jobId,
      status: 'processing',
      progress: 38,
      current_step: 'Extracting dashcam frames & running road-sign/VRU CV pass...',
      error: null,
    }
  }
  if (state.polls === 2) {
    return {
      job_id: jobId,
      status: 'processing',
      progress: 72,
      current_step: 'Computing IRC-73/SSD curve radius & safe speed envelope...',
      error: null,
    }
  }
  if (state.polls === 3) {
    return {
      job_id: jobId,
      status: 'processing',
      progress: 94,
      current_step: 'Generating DDHI blackspot clusters & INR countermeasure BoQ...',
      error: null,
    }
  }
  return {
    job_id: jobId,
    status: 'completed',
    progress: 100,
    current_step: 'Audit completed successfully',
    error: null,
  }
}

export function getMockExportBundle(jobId) {
  const audit = MOCK_AUDITS[jobId] || MOCK_AUDITS.preset_satara_rural
  return {
    schema_version: '1.0',
    generated_at: new Date().toISOString(),
    ...audit.telemetry,
    map: audit.map,
    interventions: audit.interventions,
    benchmarks: MOCK_BENCHMARKS,
  }
}
