import { getRiskLabelClasses } from '../utils/formatters.js'

export function RiskPill({ level }) {
  const normalized = level || 'SAFE'
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${getRiskLabelClasses(normalized)} dark:bg-white/[0.07] dark:border-white/15`}
    >
      {normalized}
    </span>
  )
}

export function SyntheticGpsPill() {
  return (
    <span className="inline-flex items-center rounded-full border border-black/10 bg-white/60 px-2.5 py-0.5 text-[11px] font-medium text-[#161618] dark:border-white/15 dark:bg-white/10 dark:text-[#E4E4E7]">
      Synthetic GPS (OSM Interpolated)
    </span>
  )
}

export function HonestFallbackPill() {
  return (
    <span className="inline-flex items-center rounded-full border border-[#F59E0B]/40 bg-[#FEF3C7]/80 px-2.5 py-0.5 text-[11px] font-semibold text-[#92400E] dark:border-[#D97706]/40 dark:bg-[#D97706]/15 dark:text-[#FCD34D]">
      Honest Fallback Active
    </span>
  )
}
