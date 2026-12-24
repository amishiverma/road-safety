import { useCallback, useEffect, useState } from 'react'
import Navbar from './components/Navbar.jsx'
import { DAY_ROAD_BG, NIGHT_ROAD_BG } from './config/backgrounds.js'
import { BRAND } from './config/brand.js'
import AnalyzerView from './pages/AnalyzerView.jsx'
import AuditLauncher from './pages/AuditLauncher.jsx'
import AuthorityMapView from './pages/AuthorityMapView.jsx'
import LandingPage from './pages/LandingPage.jsx'

export default function App() {
  const [activeTab, setActiveTab] = useState('landing')
  const [activeJobId, setActiveJobId] = useState('preset-nh48-day')
  const [safetyScore, setSafetyScore] = useState(null)
  const [seekTargetSec, setSeekTargetSec] = useState(null)

  const [isDark, setIsDark] = useState(() => {
    try {
      return localStorage.getItem('safetrace-theme') === 'dark'
    } catch {
      return false
    }
  })

  useEffect(() => {
    document.title = `${BRAND.name} — ${BRAND.tagline}`
  }, [])

  useEffect(() => {
    document.documentElement.classList.toggle('dark', isDark)
    try {
      localStorage.setItem('safetrace-theme', isDark ? 'dark' : 'light')
    } catch {
      // ignore storage errors
    }
  }, [isDark])

  const handleTabChange = useCallback((tab) => {
    setActiveTab(tab)
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [])

  const handleOpenAudit = useCallback((jobId) => {
    setActiveJobId(jobId)
    setSeekTargetSec(null)
    setActiveTab('analyzer')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [])

  const handleLaunchAudit = useCallback(() => {
    setActiveTab('launcher')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [])

  const handleExploreDemo = useCallback(() => {
    setActiveJobId('preset-nh48-day')
    setSeekTargetSec(null)
    setActiveTab('analyzer')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [])

  const handleSelectAudit = useCallback((jobId) => {
    setActiveJobId(jobId)
    setSeekTargetSec(null)
  }, [])

  const handleSummaryLoaded = useCallback((telemetry) => {
    if (!telemetry) return
    setSafetyScore(telemetry.summary?.safety_score ?? null)
  }, [])

  const handleJumpToAnalyzer = useCallback((sec) => {
    setSeekTargetSec(sec)
    setActiveTab('analyzer')
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [])

  const handleClearSeekTarget = useCallback(() => {
    setSeekTargetSec(null)
  }, [])

  if (activeTab === 'landing') {
    return (
      <LandingPage
        onLaunchAudit={handleLaunchAudit}
        onExploreDemo={handleExploreDemo}
      />
    )
  }

  return (
    <div className="relative min-h-screen overflow-x-clip text-[#111315] dark:text-[#F4F4F5] print:bg-white print:text-[#111315]">
      {/* Fixed Dual Road Backdrop — kept SHARP, tint controlled by --road-veil-opacity in src/index.css */}
      <div className="pointer-events-none fixed inset-0 z-0 overflow-hidden print:hidden" aria-hidden="true">
        <img
          src={DAY_ROAD_BG}
          alt=""
          className={`absolute inset-0 h-full w-full object-cover transition-opacity duration-700 ${isDark ? 'opacity-0' : 'opacity-100'
            }`}
        />
        <img
          src={NIGHT_ROAD_BG}
          alt=""
          className={`absolute inset-0 h-full w-full object-cover transition-opacity duration-700 ${isDark ? 'opacity-100' : 'opacity-0'
            }`}
        />

        {/* Light theme veil controlled by --road-veil-opacity */}
        <div
          className={`road-veil-light absolute inset-0 transition-opacity duration-700 ${
            isDark ? 'opacity-0' : 'opacity-100'
          }`}
        />

        {/* Dark theme veil controlled by --road-veil-opacity */}
        <div
          className={`road-veil-dark absolute inset-0 transition-opacity duration-700 ${
            isDark ? 'opacity-100' : 'opacity-0'
          }`}
        />
      </div>

      {/* Foreground Rounded Shell Canvas */}
      <div className="relative z-10 min-h-screen">
        <Navbar
          activeTab={activeTab}
          onTabChange={handleTabChange}
          safetyScore={safetyScore}
          isDark={isDark}
          onToggleTheme={() => setIsDark((prev) => !prev)}
        />

        <main className="mx-auto max-w-[1260px] space-y-4 px-5 pb-6 pt-20 print:max-w-none print:p-0">
          {activeTab === 'launcher' && (
            <AuditLauncher onOpenAudit={handleOpenAudit} />
          )}
          {activeTab === 'analyzer' && (
            <AnalyzerView
              jobId={activeJobId}
              isDark={isDark}
              onSelectAudit={handleSelectAudit}
              seekTargetSec={seekTargetSec}
              onClearSeekTarget={handleClearSeekTarget}
              onSummaryLoaded={handleSummaryLoaded}
              onOpenMap={() => handleTabChange('map')}
            />
          )}
          {activeTab === 'map' && (
            <AuthorityMapView
              jobId={activeJobId}
              onSummaryLoaded={handleSummaryLoaded}
              onJumpToAnalyzer={handleJumpToAnalyzer}
            />
          )}
        </main>
      </div>
    </div>
  )
}
