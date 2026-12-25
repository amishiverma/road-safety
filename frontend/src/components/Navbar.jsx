import { Activity, Compass, Map as MapIcon, Moon, Sun } from 'lucide-react'
import { BRAND } from '../config/brand.js'
import { getScoreClasses } from '../utils/formatters.js'

const DOCK_ITEMS = [
  { id: 'launcher', label: 'Corridor Setup', icon: Compass },
  { id: 'analyzer', label: 'Telemetry Studio', icon: Activity },
  { id: 'map', label: 'Authority Map', icon: MapIcon },
]

export default function Navbar({ activeTab, onTabChange, safetyScore, isDark, onToggleTheme }) {
  return (
    <div className="fixed inset-x-0 top-3 z-50 px-5 print:hidden">
      <header className="mx-auto flex max-w-[1260px] items-center justify-between gap-2.5">
        {/* Left Brand (unboxed logo + wordmark, returns to LandingPage) */}
        <button
          type="button"
          onClick={() => onTabChange('landing')}
          title="Return to Overview"
          className="flex items-center gap-2.5 text-left transition hover:opacity-90 focus:outline-none"
        >
          <img
            src={BRAND.logo}
            alt={BRAND.name}
            className="h-9 w-auto object-contain drop-shadow-[0_1px_4px_rgba(0,0,0,0.28)] sm:h-10"
          />
          <span className="text-[15px] font-bold tracking-tight text-[#111315] drop-shadow-[0_1px_2px_rgba(255,255,255,0.45)] dark:text-[#F4F4F5] dark:drop-shadow-[0_1px_6px_rgba(0,0,0,0.65)]">
            {BRAND.name}
          </span>
        </button>

        {/* Center Detached Circular / Pill Icon Dock */}
        <nav
          aria-label="Primary Views"
          className="spatial-pill flex items-center gap-1 rounded-full px-1.5 py-1"
        >
          {DOCK_ITEMS.map(({ id, label, icon: Icon }) => {
            const isActive = activeTab === id
            return (
              <button
                key={id}
                type="button"
                onClick={() => onTabChange(id)}
                title={label}
                aria-label={label}
                className={`group flex h-8 items-center justify-center gap-1.5 rounded-full transition-all duration-200 ${isActive
                  ? 'bg-[#18181B] px-3 text-white shadow-sm dark:bg-[#F4F4F5] dark:text-[#18181B]'
                  : 'w-8 text-[#374151] hover:bg-black/[0.06] hover:text-[#111315] dark:text-[#D4D4D8] dark:hover:bg-white/10 dark:hover:text-white'
                  }`}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" />
                {isActive && (
                  <span className="hidden whitespace-nowrap text-xs font-semibold sm:inline">
                    {label}
                  </span>
                )}
              </button>
            )
          })}
        </nav>

        {/* Right Controls: Theme Toggle + Score Capsule */}
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={onToggleTheme}
            aria-label={isDark ? 'Switch to day theme' : 'Switch to night theme'}
            title={isDark ? 'Day Theme' : 'Night Theme'}
            className="spatial-pill flex h-10 w-10 items-center justify-center rounded-full text-[#111315] transition hover:scale-105 dark:text-[#F4F4F5]"
          >
            {isDark ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>

          <div
            className={`spatial-pill num-tab hidden h-10 items-center gap-1.5 rounded-full px-3 text-xs font-semibold sm:flex ${safetyScore != null
              ? `${getScoreClasses(safetyScore)} dark:bg-zinc-950/50 dark:border-white/15 dark:text-[#F4F4F5]`
              : 'text-[#374151] dark:text-[#D4D4D8]'
              }`}
          >
            <span className="font-normal opacity-80">Score</span>
            <span className="text-xs font-bold">
              {safetyScore != null ? `${safetyScore}/100` : '—'}
            </span>
          </div>
        </div>
      </header>
    </div>
  )
}
