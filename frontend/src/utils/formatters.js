export function formatINR(amount) {
  if (amount == null || Number.isNaN(Number(amount))) return '₹0'
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(Number(amount))
}

export function formatTimeSec(sec) {
  const safe = Math.max(0, Math.round(Number(sec) || 0))
  const mins = Math.floor(safe / 60)
  const rem = safe % 60
  return `${String(mins).padStart(2, '0')}:${String(rem).padStart(2, '0')}`
}

const DETECTION_LABELS = {
  sharp_curve_ahead: 'Sharp Curve Ahead',
  missing_chevron_board: 'Missing Chevron Board',
  oncoming_highbeam_glare: 'Oncoming High-Beam Glare',
  unmarked_pedestrian: 'Unmarked Pedestrian',
  standing_water_hydroplane: 'Standing Water / Hydroplane',
  obscured_lane_marking: 'Obscured Lane Marking',
  vru_crossing_zone: 'VRU Crossing Zone',
  faded_zebra_marking: 'Faded Zebra Marking',
  shoulder_drop_off: 'Shoulder Drop-off',
}

export function formatDetectionLabel(raw) {
  if (!raw) return ''
  const key = String(raw).trim()
  if (DETECTION_LABELS[key]) return DETECTION_LABELS[key]
  return key
    .split(/[_-]+/)
    .filter(Boolean)
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1).toLowerCase())
    .join(' ')
}

export function formatSpeedMargin(actual, safe) {
  const delta = Math.round(Number(actual) - Number(safe))
  if (delta <= 0) {
    return {
      text: `${Math.abs(delta)} km/h safe margin`,
      isOver: false,
      delta,
      colorClass: 'text-[#15803D]',
    }
  }
  return {
    text: `+${delta} km/h over V_safe`,
    isOver: true,
    delta,
    colorClass: delta >= 12 ? 'text-[#C92A2A]' : 'text-[#B45309]',
  }
}

export function getRiskColor(riskLevel) {
  switch (riskLevel) {
    case 'CRITICAL':
      return '#C92A2A'
    case 'CAUTION':
      return '#B45309'
    case 'SAFE':
    default:
      return '#15803D'
  }
}

export function getRiskLabelClasses(riskLevel) {
  switch (riskLevel) {
    case 'CRITICAL':
      return 'text-[#C92A2A] bg-[#FEF2F2] border-[#FECACA]'
    case 'CAUTION':
      return 'text-[#B45309] bg-[#FFFBEB] border-[#FDE68A]'
    case 'SAFE':
    default:
      return 'text-[#15803D] bg-[#F0FDF4] border-[#BBF7D0]'
  }
}

export function getRiskDotClass(riskLevel) {
  switch (riskLevel) {
    case 'CRITICAL':
      return 'bg-[#C92A2A]'
    case 'CAUTION':
      return 'bg-[#B45309]'
    case 'SAFE':
    default:
      return 'bg-[#15803D]'
  }
}

export function getSeverityClasses(severity) {
  switch (String(severity || '').toUpperCase()) {
    case 'CRITICAL':
    case 'HIGH':
      return 'text-[#C92A2A] bg-[#FEF2F2] border-[#FECACA]'
    case 'MEDIUM':
    case 'MODERATE':
    case 'CAUTION':
      return 'text-[#B45309] bg-[#FFFBEB] border-[#FDE68A]'
    default:
      return 'text-[#15803D] bg-[#F0FDF4] border-[#BBF7D0]'
  }
}

export function getConditionMeta(condition) {
  switch (condition) {
    case 'night_glare':
      return { label: 'Night Glare', short: 'Night', accent: '#3F3F46' }
    case 'night_clear':
      return { label: 'Night Clear', short: 'Night', accent: '#3F3F46' }
    case 'rain_low_vis':
      return { label: 'Rain / Low Vis', short: 'Rain', accent: '#475569' }
    case 'day':
    case 'day_rural':
    default:
      return { label: 'Day Rural', short: 'Day', accent: '#15803D' }
  }
}

export function getScoreClasses(score) {
  if (score >= 80) return 'text-[#15803D] bg-[#F0FDF4] border-[#BBF7D0]'
  if (score >= 60) return 'text-[#B45309] bg-[#FFFBEB] border-[#FDE68A]'
  return 'text-[#C92A2A] bg-[#FEF2F2] border-[#FECACA]'
}

export function computeCriticalIntervals(timeline) {
  if (!Array.isArray(timeline) || timeline.length === 0) return []
  const intervals = []
  let start = null
  let last = null

  for (const pt of timeline) {
    if (pt.risk_level === 'CRITICAL') {
      if (start === null) start = pt.t_sec
      last = pt.t_sec
    } else if (start !== null) {
      intervals.push({ start, end: last === start ? start + 1 : last })
      start = null
      last = null
    }
  }
  if (start !== null) {
    intervals.push({ start, end: last === start ? start + 1 : last })
  }
  return intervals
}

export function extractYouTubeId(url) {
  if (!url || typeof url !== 'string') return null
  const trimmed = url.trim()
  const patterns = [
    /(?:youtube\.com\/watch\?.*v=)([a-zA-Z0-9_-]{11})/,
    /(?:youtu\.be\/)([a-zA-Z0-9_-]{11})/,
    /(?:youtube\.com\/shorts\/)([a-zA-Z0-9_-]{11})/,
    /(?:youtube\.com\/embed\/)([a-zA-Z0-9_-]{11})/,
  ]
  for (const re of patterns) {
    const match = trimmed.match(re)
    if (match && match[1]) return match[1]
  }
  return null
}

export function findNearestTimelinePoint(timeline, tSec) {
  if (!Array.isArray(timeline) || timeline.length === 0) return null
  let best = timeline[0]
  let bestDiff = Math.abs(best.t_sec - tSec)
  for (let i = 1; i < timeline.length; i++) {
    const diff = Math.abs(timeline[i].t_sec - tSec)
    if (diff < bestDiff) {
      bestDiff = diff
      best = timeline[i]
    }
  }
  return best
}
