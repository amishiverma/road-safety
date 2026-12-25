import { useEffect, useState } from 'react'
import { AlertCircle, X } from 'lucide-react'
import { fetchBenchmarks } from '../api/client.js'
import { BRAND } from '../config/brand.js'
import { getConditionMeta } from '../utils/formatters.js'

function MetricBar({ label, value, colorHex }) {
  const pct = Math.max(0, Math.min(100, Number(value) || 0))
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between text-xs">
        <span className="text-[#52525B] dark:text-[#A1A1AA]">{label}</span>
        <span className="num-tab font-semibold text-[#161618] dark:text-[#F4F4F5]">
          {pct.toFixed(1)}%
        </span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-black/[0.08] dark:bg-white/10">
        <div
          className="h-full rounded-full transition-all duration-500"
          style={{ width: `${pct}%`, backgroundColor: colorHex }}
        />
      </div>
    </div>
  )
}

export default function BenchmarksDrawer({ open, onClose }) {
  const [benchmarks, setBenchmarks] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!open) return
    let active = true

    async function load() {
      setLoading(true)
      setError(null)
      try {
        const data = await fetchBenchmarks()
        const list = Array.isArray(data) ? data : data?.conditions ?? []
        if (active) setBenchmarks(list)
      } catch (err) {
        if (active) setError(err?.message || 'Failed to load model benchmarks')
      } finally {
        if (active) setLoading(false)
      }
    }

    load()
    return () => {
      active = false
    }
  }, [open])

  if (!open) return null

  return (
    <div className="fixed inset-0 z-[1200] flex justify-end p-3 sm:p-4 print:hidden" role="dialog" aria-modal="true">
      <div
        className="absolute inset-0 bg-[#161618]/25 backdrop-blur-sm dark:bg-black/55"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className="glass-nav relative flex h-full w-full max-w-md flex-col overflow-hidden rounded-3xl">
        <div className="flex items-center justify-between border-b border-black/[0.08] px-6 py-4 dark:border-white/10">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[#6B6B70] dark:text-[#A1A1AA]">
              Model Transparency
            </p>
            <h2 className="text-base font-semibold text-[#161618] dark:text-[#F4F4F5]">
              Model Honesty Benchmarks
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-full border border-black/10 p-1.5 text-[#52525B] transition hover:bg-black/5 dark:border-white/15 dark:text-[#D4D4D8] dark:hover:bg-white/10"
            aria-label="Close benchmarks drawer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-5">
          <div className="rounded-2xl border border-[#D97706]/25 bg-[#FEF3C7]/60 p-4 text-xs leading-relaxed text-[#78350F] dark:border-[#D97706]/30 dark:bg-[#D97706]/10 dark:text-[#FDE68A]">
            <p className="mb-1 font-semibold">Honest Fallback Policy</p>
            When visual confidence drops below threshold during glare or monsoon spray,{' '}
            {BRAND.name} flags the interval and falls back to physics-only IRC-73/SSD geometry.
          </div>

          {loading && (
            <div className="space-y-3">
              {[1, 2, 3].map((idx) => (
                <div key={idx} className="h-40 animate-pulse rounded-2xl bg-black/5 dark:bg-white/5" />
              ))}
            </div>
          )}

          {error && (
            <div className="flex items-center gap-2 rounded-2xl border border-[#DC2626]/30 bg-[#FEF2F2] p-3.5 text-xs text-[#B91C1C] dark:bg-[#DC2626]/10 dark:text-[#FCA5A5]">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          {!loading &&
            !error &&
            (benchmarks || []).map((row) => {
              const meta = getConditionMeta(row.condition)
              const signRecall = row.sign_recall ?? row.sign_recall_pct ?? 0
              const vruPrecision = row.vru_precision ?? row.vru_precision_pct ?? 0
              const notes = row.notes ?? row.failure_mode ?? ''
              return (
                <div
                  key={row.condition}
                  className="space-y-3 rounded-2xl border border-black/[0.06] bg-white/50 p-4 dark:border-white/10 dark:bg-white/[0.04]"
                >
                  <div className="flex items-center justify-between gap-2 border-b border-black/[0.06] pb-2 dark:border-white/10">
                    <span className="text-sm font-semibold text-[#161618] dark:text-[#F4F4F5]">
                      {meta.label}
                    </span>
                    <span className="text-xs text-[#6B6B70] dark:text-[#A1A1AA]">
                      Confidence{' '}
                      <strong className="num-tab text-[#161618] dark:text-[#F4F4F5]">
                        {(Number(row.avg_cv_confidence) * 100).toFixed(0)}%
                      </strong>
                    </span>
                  </div>

                  <div className="space-y-2.5">
                    <MetricBar label="Traffic Sign Recall" value={signRecall} colorHex="#15803D" />
                    <MetricBar label="VRU Detection Precision" value={vruPrecision} colorHex="#D95D39" />
                    <MetricBar label="Honest Fallback Rate" value={row.fallback_rate_pct} colorHex="#B45309" />
                  </div>

                  {notes && (
                    <p className="border-t border-black/[0.06] pt-2 text-xs leading-relaxed text-[#52525B] dark:border-white/10 dark:text-[#A1A1AA]">
                      <span className="font-semibold text-[#161618] dark:text-[#E4E4E7]">Failure Mode: </span>
                      {notes}
                    </p>
                  )}
                </div>
              )
            })}
        </div>
      </aside>
    </div>
  )
}
