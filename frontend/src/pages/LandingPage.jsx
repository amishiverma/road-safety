import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AnimatePresence,
  motion,
  useMotionValueEvent,
  useScroll,
  useSpring,
  useTransform,
} from 'framer-motion'
import { ArrowDown, ArrowRight } from 'lucide-react'
import { BRAND } from '../config/brand.js'
import { HERO_FRAMES, getHeroFrameUrl } from '../config/heroFrames.js'

const ACTS = [
  {
    id: 0,
    num: '01',
    label: 'The Myth',
    range: [0.0, 0.24],
    eyebrow: `${BRAND.name.toUpperCase()} · COERS DDHI AUDITOR`,
    headline: 'Static speed signs lie on Indian highways.',
    subtext: '60 km/h feels safe in daylight—until the road turns blind.',
    showScrollPrompt: true,
    showCtas: false,
  },
  {
    id: 1,
    num: '02',
    label: 'The Danger',
    range: [0.25, 0.52],
    eyebrow: 'NIGHT & MONSOON CONDITIONS',
    headline: 'Night glare. Monsoon rain. Hidden hazards.',
    subtext: 'When vision fails and curves tighten, posted limits become fatal speed traps.',
    showScrollPrompt: false,
    showCtas: false,
  },
  {
    id: 2,
    num: '03',
    label: 'AI + Physics',
    range: [0.53, 0.77],
    eyebrow: 'IRC-73 / SSD ENGINE',
    headline: 'AI vision meets IRC road physics.',
    subtext:
      'Real-time hazard detection paired with curve-radius math—and an Honest Fallback when storms blind the camera.',
    showScrollPrompt: false,
    showCtas: false,
  },
  {
    id: 3,
    num: '04',
    label: 'Actionable Plan',
    range: [0.78, 1.0],
    eyebrow: 'DISTRICT ROAD SAFETY COMMITTEE',
    headline: 'Every blackspot mapped. Every fix priced.',
    subtext:
      'Turn any dashcam clip into a print-ready District Road Safety intervention plan in minutes.',
    showScrollPrompt: false,
    showCtas: true,
  },
]

function getActIndexForProgress(progress) {
  if (progress < 0.245) return 0
  if (progress < 0.525) return 1
  if (progress < 0.775) return 2
  return 3
}

function drawCoverImage(ctx, img, canvasWidth, canvasHeight) {
  if (!img || !img.complete || img.naturalWidth === 0) return
  const imgW = img.naturalWidth
  const imgH = img.naturalHeight
  const scale = Math.max(canvasWidth / imgW, canvasHeight / imgH) * 1.04
  const drawW = imgW * scale
  const drawH = imgH * scale
  const offsetX = (canvasWidth - drawW) / 2
  const offsetY = (canvasHeight - drawH) / 2
  ctx.imageSmoothingEnabled = true
  ctx.imageSmoothingQuality = 'high'
  ctx.drawImage(img, offsetX, offsetY, drawW, drawH)
}

export default function LandingPage({ onLaunchAudit, onExploreDemo }) {
  const containerRef = useRef(null)
  const canvasRef = useRef(null)
  const framesCacheRef = useRef(new Map())
  const lastDrawnFrameRef = useRef(-1)
  const rafRef = useRef(null)

  const [loadedCount, setLoadedCount] = useState(0)
  const [activeAct, setActiveAct] = useState(0)

  const { scrollYProgress } = useScroll({
    target: containerRef,
    offset: ['start start', 'end end'],
  })

  const smoothProgress = useSpring(scrollYProgress, {
    stiffness: 180,
    damping: 32,
    restDelta: 0.0005,
  })

  const frameMotion = useTransform(smoothProgress, [0, 1], [1, HERO_FRAMES.TOTAL_FRAMES])
  const progressBarScaleX = useTransform(smoothProgress, [0, 1], [0, 1])

  const renderFrame = useCallback((frameIndex) => {
    const canvas = canvasRef.current
    if (!canvas) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const clamped = Math.max(1, Math.min(HERO_FRAMES.TOTAL_FRAMES, frameIndex))
    const cache = framesCacheRef.current
    let img = cache.get(clamped)

    // Fallback to nearest already-loaded frame while scrubbing quickly during preload
    if (!img || !img.complete || img.naturalWidth === 0) {
      for (let d = 1; d < 24; d++) {
        const back = cache.get(clamped - d)
        if (back && back.complete && back.naturalWidth > 0) {
          img = back
          break
        }
        const fwd = cache.get(clamped + d)
        if (fwd && fwd.complete && fwd.naturalWidth > 0) {
          img = fwd
          break
        }
      }
      if (!img) {
        img = cache.get(1)
      }
    }

    if (!img || !img.complete || img.naturalWidth === 0) return

    const rect = canvas.getBoundingClientRect()
    const dpr = Math.min(window.devicePixelRatio || 1, 2)
    const targetW = Math.max(1, Math.round(rect.width * dpr))
    const targetH = Math.max(1, Math.round(rect.height * dpr))

    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW
      canvas.height = targetH
    }

    ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
    ctx.clearRect(0, 0, rect.width, rect.height)
    drawCoverImage(ctx, img, rect.width, rect.height)
  }, [])

  const scheduleDraw = useCallback(
    (frameIndex, force = false) => {
      if (!force && lastDrawnFrameRef.current === frameIndex) return
      lastDrawnFrameRef.current = frameIndex
      if (rafRef.current) cancelAnimationFrame(rafRef.current)
      rafRef.current = requestAnimationFrame(() => {
        renderFrame(frameIndex)
        rafRef.current = null
      })
    },
    [renderFrame],
  )

  // Preload frame 0001 immediately, then progressively preload remaining frames
  useEffect(() => {
    let cancelled = false
    const cache = framesCacheRef.current
    const total = HERO_FRAMES.TOTAL_FRAMES
    let count = 0

    function loadSingle(idx, onFirstReady) {
      if (cache.has(idx)) {
        count += 1
        return Promise.resolve()
      }
      return new Promise((resolve) => {
        const img = new Image()
        img.decoding = 'async'
        img.onload = () => {
          if (cancelled) {
            resolve()
            return
          }
          cache.set(idx, img)
          count += 1
          setLoadedCount(count)
          if (idx === 1 && onFirstReady) onFirstReady()
          resolve()
        }
        img.onerror = () => {
          if (!cancelled) {
            count += 1
            setLoadedCount(count)
          }
          resolve()
        }
        img.src = getHeroFrameUrl(idx)
      })
    }

    async function preloadAll() {
      // Frame 1 first for zero blank flash
      await loadSingle(1, () => {
        scheduleDraw(1, true)
      })

      if (cancelled) return

      // Preload remaining frames in small concurrent batches so UI stays responsive
      const batchSize = 10
      for (let start = 2; start <= total; start += batchSize) {
        if (cancelled) break
        const batch = []
        for (let i = start; i < start + batchSize && i <= total; i++) {
          batch.push(loadSingle(i))
        }
        await Promise.all(batch)
      }
    }

    preloadAll()

    return () => {
      cancelled = true
      if (rafRef.current) {
        cancelAnimationFrame(rafRef.current)
        rafRef.current = null
      }
    }
  }, [scheduleDraw])

  // Redraw crisp canvas on viewport resize
  useEffect(() => {
    function handleResize() {
      const current = lastDrawnFrameRef.current > 0 ? lastDrawnFrameRef.current : 1
      scheduleDraw(current, true)
    }
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [scheduleDraw])

  // Sync scroll progress to frame index and active story act
  useMotionValueEvent(frameMotion, 'change', (latest) => {
    const idx = Math.max(1, Math.min(HERO_FRAMES.TOTAL_FRAMES, Math.round(latest)))
    scheduleDraw(idx)
  })

  useMotionValueEvent(smoothProgress, 'change', (latest) => {
    const nextAct = getActIndexForProgress(latest)
    setActiveAct((prev) => (prev === nextAct ? prev : nextAct))
  })

  const currentAct = ACTS[activeAct]
  const preloadPct = Math.min(100, Math.round((loadedCount / HERO_FRAMES.TOTAL_FRAMES) * 100))
  const isFullyLoaded = loadedCount >= HERO_FRAMES.TOTAL_FRAMES

  return (
    <div ref={containerRef} className="relative h-[480vh] w-full bg-zinc-950 text-white">
      {/* Sticky Full-Screen Canvas Stage */}
      <div className="sticky top-0 h-screen w-full overflow-hidden bg-zinc-950">
        <canvas
          ref={canvasRef}
          aria-label="Highway corridor dashcam sequence"
          className="absolute inset-0 h-full w-full"
        />

        {/* Cinematic vignette scrim for crisp white typography */}
        <div
          className="pointer-events-none absolute inset-0 bg-gradient-to-b from-black/55 via-black/30 to-black/75"
          aria-hidden="true"
        />
        <div
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              'radial-gradient(ellipse 80% 70% at 50% 50%, transparent 40%, rgba(9,9,11,0.52) 100%)',
          }}
          aria-hidden="true"
        />

        {/* Layer A: Lower dashboard blend */}
        <div
          className="pointer-events-none absolute inset-x-0 bottom-0 h-48 bg-gradient-to-t from-[#050608] via-[#050608]/65 to-transparent"
          aria-hidden="true"
        />
        {/* Layer B: Smooth corner radial feather (right watermark blend + subtle left balance) */}
        <div
          className="pointer-events-none absolute bottom-0 right-0 h-[42vh] w-[46vw]"
          style={{
            background:
              'radial-gradient(ellipse at 92% 92%, rgba(5,6,8,0.98) 0%, rgba(5,6,8,0.88) 28%, rgba(5,6,8,0.45) 55%, transparent 80%)',
          }}
          aria-hidden="true"
        />
        <div
          className="pointer-events-none absolute bottom-0 left-0 h-[42vh] w-[46vw] opacity-50"
          style={{
            background:
              'radial-gradient(ellipse at 8% 92%, rgba(5,6,8,0.98) 0%, rgba(5,6,8,0.88) 28%, rgba(5,6,8,0.45) 55%, transparent 80%)',
          }}
          aria-hidden="true"
        />

        {/* Minimal Floating Top Bar (Brand + Skip/Enter CTA) */}
        <div className="absolute inset-x-0 top-0 z-30 flex items-center justify-between px-5 pt-5 sm:px-8 sm:pt-6">
          <div className="flex items-center gap-2.5 rounded-full border border-white/15 bg-black/35 px-3.5 py-2 backdrop-blur-xl">
            <span className="flex h-6 w-6 items-center justify-center rounded-full bg-white">
              <svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M2.5 13L6.2 3H9.8L13.5 13"
                  stroke="#161618"
                  strokeWidth="1.7"
                  strokeLinecap="round"
                />
                <path d="M8 5V7.5M8 10V12.5" stroke="#D95D39" strokeWidth="1.9" strokeLinecap="round" />
              </svg>
            </span>
            <span className="text-sm font-semibold tracking-tight text-white">{BRAND.name}</span>
          </div>

          <div className="flex items-center gap-2.5">
            {!isFullyLoaded && (
              <div className="num-tab hidden items-center gap-2 rounded-full border border-white/15 bg-black/40 px-3.5 py-2 text-xs font-medium text-white/85 backdrop-blur-xl sm:flex">
                <span>Loading corridor</span>
                <span className="font-semibold text-white">{preloadPct}%</span>
              </div>
            )}
            <button
              type="button"
              onClick={onLaunchAudit}
              className="group inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/15 px-4 py-2 text-xs font-semibold text-white shadow-lg backdrop-blur-xl transition hover:bg-white hover:text-zinc-950 sm:text-sm"
            >
              <span>Enter Platform</span>
              <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            </button>
          </div>
        </div>

        {/* Center Editorial Story Beats (4 Acts) */}
        <div className="pointer-events-none absolute inset-0 z-20 flex items-center justify-center px-6 sm:px-10">
          <div className="mx-auto flex w-full max-w-4xl flex-col items-center text-center">
            <AnimatePresence mode="wait">
              <motion.div
                key={currentAct.id}
                initial={{ opacity: 0, y: 34, filter: 'blur(10px)' }}
                animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
                exit={{ opacity: 0, y: -28, filter: 'blur(8px)' }}
                transition={{ duration: 0.55, ease: [0.22, 1, 0.36, 1] }}
                className="flex flex-col items-center"
              >
                <motion.p
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.45, delay: 0.04, ease: [0.22, 1, 0.36, 1] }}
                  className="mb-5 rounded-full border border-white/20 bg-black/30 px-4 py-1.5 text-[11px] font-semibold uppercase tracking-[0.2em] text-white/85 backdrop-blur-md"
                >
                  {currentAct.eyebrow}
                </motion.p>

                <motion.h1
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.55, delay: 0.1, ease: [0.22, 1, 0.36, 1] }}
                  className="text-balance text-4xl font-bold leading-[1.03] tracking-[-0.03em] text-white drop-shadow-[0_10px_32px_rgba(0,0,0,0.55)] sm:text-6xl lg:text-[4.6rem]"
                >
                  {currentAct.headline}
                </motion.h1>

                <motion.p
                  initial={{ opacity: 0, y: 16 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.55, delay: 0.18, ease: [0.22, 1, 0.36, 1] }}
                  className="mt-6 max-w-2xl text-pretty text-base font-normal leading-relaxed text-white/82 drop-shadow-[0_4px_16px_rgba(0,0,0,0.5)] sm:text-lg lg:text-xl"
                >
                  {currentAct.subtext}
                </motion.p>

                {currentAct.showCtas && (
                  <motion.div
                    initial={{ opacity: 0, y: 18 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.5, delay: 0.24, ease: [0.22, 1, 0.36, 1] }}
                    className="pointer-events-auto mt-9 flex flex-wrap items-center justify-center gap-3.5"
                  >
                    <button
                      type="button"
                      onClick={onLaunchAudit}
                      className="group inline-flex items-center gap-2 rounded-full bg-white px-7 py-3.5 text-sm font-semibold text-zinc-950 shadow-2xl transition hover:scale-[1.02] hover:bg-[#D95D39] hover:text-white sm:text-base"
                    >
                      <span>Launch Safety Audit</span>
                      <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                    </button>
                    <button
                      type="button"
                      onClick={onExploreDemo}
                      className="inline-flex items-center gap-2 rounded-full border border-white/25 bg-white/12 px-7 py-3.5 text-sm font-semibold text-white backdrop-blur-xl transition hover:scale-[1.02] hover:bg-white/22 sm:text-base"
                    >
                      <span>Explore Live Demo</span>
                    </button>
                  </motion.div>
                )}
              </motion.div>
            </AnimatePresence>
          </div>
        </div>

        {/* Bottom Scroll Prompt (Act 1) & Curved Progress HUD */}
        <div className="pointer-events-none absolute inset-x-0 bottom-0 z-30 flex flex-col items-center gap-4 px-6 pb-6 sm:pb-8">
          <AnimatePresence>
            {currentAct.showScrollPrompt && (
              <motion.div
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 8 }}
                transition={{ duration: 0.35 }}
                className="flex flex-col items-center gap-1.5 text-xs font-medium text-white/80"
              >
                <span>Scroll to trace the corridor</span>
                <motion.span
                  animate={{ y: [0, 5, 0] }}
                  transition={{ duration: 1.6, repeat: Infinity, ease: 'easeInOut' }}
                >
                  <ArrowDown className="h-4 w-4 text-white/90" />
                </motion.span>
              </motion.div>
            )}
          </AnimatePresence>

          <div className="flex w-full max-w-md items-center gap-3.5 rounded-full border border-white/15 bg-black/40 px-4 py-2.5 backdrop-blur-xl">
            <span className="num-tab shrink-0 text-xs font-semibold text-white">
              {currentAct.num} / 04
            </span>
            <div className="relative h-[2px] flex-1 overflow-hidden rounded-full bg-white/20">
              <motion.div
                style={{ scaleX: progressBarScaleX, transformOrigin: '0% 50%' }}
                className="absolute inset-0 bg-[#D95D39]"
              />
            </div>
            <span className="shrink-0 text-xs font-medium text-white/80">
              {currentAct.label}
            </span>
          </div>
        </div>
      </div>
    </div>
  )
}
