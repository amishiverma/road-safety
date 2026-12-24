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
        {/* Left Brand Pill (returns to LandingPage) */}
        <button
          type="button"
          onClick={() => onTabChange('landing')}
          title="Return to Overview"
          className="spatial-pill flex items-center gap-2 rounded-full px-3 py-1.5 text-left transition hover:scale-[1.02]"
        >
          <span className="flex h-6 w-6 items-center justify-center rounded-full bg-[#18181B] dark:bg-white">
            <svg width="12" height="12" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M2.5 13L6.2 3H9.8L13.5 13"
                className="stroke-white dark:stroke-[#18181B]"
                strokeWidth="1.6"
                strokeLinecap="round"
              />
              <path
                d="M8 5V7.5M8 10V12.5"
                stroke="#D95D39"
                strokeWidth="1.9"
                strokeLinecap="round"
              />
            </svg>
          </span>
          <div className="leading-tight">
            <div className="text-[13px] font-bold tracking-tight text-[#111315] dark:text-[#F4F4F5]">
              {BRAND.name}
            </div>
            <div className="hidden text-[9px] font-medium text-[#4B5563] dark:text-[#A1A1AA] sm:block">
              CoERS DDHI
            </div>
          </div>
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
                className={`group flex h-8 items-center justify-center gap-1.5 rounded-full transition-all duration-200 ${
                  isActive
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
            className={`spatial-pill num-tab hidden h-10 items-center gap-1.5 rounded-full px-3 text-xs font-semibold sm:flex ${
              safetyScore != null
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
