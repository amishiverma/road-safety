import axios from 'axios'
import {
  MOCK_AUDITS,
  MOCK_BENCHMARKS,
  MOCK_CORRIDORS,
  MOCK_PRESETS,
  createMockUploadJob,
  getMockExportBundle,
  getMockJobStatus,
} from '../mocks/mockData.js'

export const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false'
export const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'

const http = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
})

export function resolveAssetUrl(url) {
  if (!url || typeof url !== 'string') return url
  if (url.startsWith('/static')) {
    return `${API_BASE.replace(/\/+$/, '')}${url}`
  }
  return url
}

function normalizeBenchmarks(data) {
  const list = Array.isArray(data) ? data : data?.conditions ?? []
  return list.map((item) => {
    const rawSign = Number(item.sign_recall_pct ?? item.sign_recall ?? 0)
    const rawVru = Number(item.vru_precision_pct ?? item.vru_precision ?? 0)
    const signRecallPct = item.sign_recall_pct != null ? rawSign : rawSign <= 1 ? Number((rawSign * 100).toFixed(1)) : rawSign
    const vruPrecisionPct = item.vru_precision_pct != null ? rawVru : rawVru <= 1 ? Number((rawVru * 100).toFixed(1)) : rawVru
    const notes = item.notes ?? item.failure_mode ?? ''
    const fallbackRate = Number(item.fallback_rate_pct ?? 0)
    return {
      ...item,
      sign_recall_pct: signRecallPct,
      sign_recall: signRecallPct,
      vru_precision_pct: vruPrecisionPct,
      vru_precision: vruPrecisionPct,
      fallback_rate_pct: fallbackRate,
      failure_mode: notes,
      notes,
    }
  })
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

function getAuditOrFallback(jobId) {
  return MOCK_AUDITS[jobId] || MOCK_AUDITS.preset_satara_rural
}

// 1. GET /api/v1/presets
export async function fetchPresets() {
  if (USE_MOCK) {
    await delay(120)
    return MOCK_PRESETS
  }
  const { data } = await http.get('/api/v1/presets')
  if (!Array.isArray(data)) return []
  return data.map((preset) => ({
    ...preset,
    video_url: resolveAssetUrl(preset.video_url),
    thumbnail_url: resolveAssetUrl(preset.thumbnail_url),
  }))
}

// 2. GET /api/v1/geo/corridors
export async function fetchCorridors() {
  if (USE_MOCK) {
    await delay(120)
    return MOCK_CORRIDORS
  }
  const { data } = await http.get('/api/v1/geo/corridors')
  return data
}

// 3. POST /api/v1/audits/upload
export async function uploadAudit(formData) {
  if (USE_MOCK) {
    await delay(300)
    return createMockUploadJob(formData)
  }
  const { data } = await http.post('/api/v1/audits/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

// 4. GET /api/v1/audits/{job_id}/status
export async function fetchAuditStatus(jobId) {
  if (USE_MOCK) {
    await delay(100)
    return getMockJobStatus(jobId)
  }
  const { data } = await http.get(`/api/v1/audits/${encodeURIComponent(jobId)}/status`)
  return data
}

// 5. GET /api/v1/audits/{job_id}/telemetry
export async function fetchAuditTelemetry(jobId) {
  if (USE_MOCK) {
    await delay(150)
    return getAuditOrFallback(jobId).telemetry
  }
  const { data } = await http.get(`/api/v1/audits/${encodeURIComponent(jobId)}/telemetry`)
  return {
    ...data,
    video_url: resolveAssetUrl(data?.video_url),
  }
}

// 6. GET /api/v1/audits/{job_id}/map
export async function fetchAuditMap(jobId) {
  if (USE_MOCK) {
    await delay(150)
    return getAuditOrFallback(jobId).map
  }
  const { data } = await http.get(`/api/v1/audits/${encodeURIComponent(jobId)}/map`)
  return {
    ...data,
    blackspots: Array.isArray(data?.blackspots)
      ? data.blackspots.map((bs) => ({
          ...bs,
          snapshot_url: resolveAssetUrl(bs.snapshot_url),
        }))
      : [],
  }
}

// 7. GET /api/v1/audits/{job_id}/interventions
export async function fetchAuditInterventions(jobId) {
  if (USE_MOCK) {
    await delay(150)
    return getAuditOrFallback(jobId).interventions
  }
  const { data } = await http.get(`/api/v1/audits/${encodeURIComponent(jobId)}/interventions`)
  return data
}

// 8. GET /api/v1/benchmarks
export async function fetchBenchmarks() {
  if (USE_MOCK) {
    await delay(120)
    return normalizeBenchmarks(MOCK_BENCHMARKS)
  }
  const { data } = await http.get('/api/v1/benchmarks')
  return normalizeBenchmarks(data)
}

// 9. GET /api/v1/audits/{job_id}/export
export async function fetchAuditExport(jobId) {
  if (USE_MOCK) {
    await delay(120)
    return getMockExportBundle(jobId)
  }
  const { data } = await http.get(`/api/v1/audits/${encodeURIComponent(jobId)}/export`)
  return data
}
