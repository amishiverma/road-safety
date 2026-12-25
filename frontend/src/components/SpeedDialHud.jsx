import { useState } from 'react'
import { motion, useMotionValueEvent, useTransform } from 'framer-motion'

const CX = 90
const CY = 78
const RADIUS = 58
const START_ANGLE = 160
const SWEEP_ANGLE = 220
const MAX_SPEED = 100
const V_SAFE_SPEED = 35

const ACT_LABELS = [
  '01 · Daylight Cruise',
  '02 · Night & Rain Danger',
  '03 · IRC Geometry Scan',
  '04 · Safe Corridor',
]

function polarToCartesian(cx, cy, r, angleDeg) {
  const rad = (angleDeg * Math.PI) / 180
  return {
    x: cx + r * Math.cos(rad),
    y: cy + r * Math.sin(rad),
  }
}

function describeArc(cx, cy, r, startDeg, endDeg) {
  const start = polarToCartesian(cx, cy, r, startDeg)
  const end = polarToCartesian(cx, cy, r, endDeg)
  const largeArc = endDeg - startDeg > 180 ? 1 : 0
  return `M ${start.x.toFixed(2)} ${start.y.toFixed(2)} A ${r} ${r} 0 ${largeArc} 1 ${end.x.toFixed(2)} ${end.y.toFixed(2)}`
}

const TRACK_PATH = describeArc(CX, CY, RADIUS, START_ANGLE, START_ANGLE + SWEEP_ANGLE)

const TICKS = Array.from({ length: 21 }, (_, idx) => {
  const speed = idx * 5
  const isMajor = speed % 10 === 0
  const angle = START_ANGLE + (speed / MAX_SPEED) * SWEEP_ANGLE
  const outer = polarToCartesian(CX, CY, RADIUS + (isMajor ? 2 : 0), angle)
  const inner = polarToCartesian(CX, CY, RADIUS - (isMajor ? 9 : 5), angle)
  return { speed, isMajor, x1: inner.x, y1: inner.y, x2: outer.x, y2: outer.y }
})

const V_SAFE_ANGLE = START_ANGLE + (V_SAFE_SPEED / MAX_SPEED) * SWEEP_ANGLE
const V_SAFE_INNER = polarToCartesian(CX, CY, RADIUS - 11, V_SAFE_ANGLE)
const V_SAFE_OUTER = polarToCartesian(CX, CY, RADIUS + 6, V_SAFE_ANGLE)
const V_SAFE_LABEL = polarToCartesian(CX, CY, RADIUS + 15, V_SAFE_ANGLE)

export default function SpeedDialHud({ smoothProgress, activeAct = 0 }) {
  const [displaySpeed, setDisplaySpeed] = useState(54)

  // Story-synced speed curve across the 4 acts
  const speedMotion = useTransform(
    smoothProgress,
    [0, 0.24, 0.36, 0.48, 0.52, 0.77, 0.9, 1],
    [54, 58, 69, 74, 74, 48, 35, 35],
  )

  const pathLength = useTransform(speedMotion, [0, MAX_SPEED], [0, 1])
  const needleRotate = useTransform(speedMotion, [0, MAX_SPEED], [-110, 110])
  const needleTransform = useTransform(needleRotate, (deg) => `rotate(${deg.toFixed(2)} ${CX} ${CY})`)

  // Smooth emerald -> amber -> crimson -> amber -> emerald arc color
  const arcColor = useTransform(
    smoothProgress,
    [0, 0.24, 0.33, 0.46, 0.56, 0.74, 0.86, 1],
    ['#10B981', '#10B981', '#F59E0B', '#EF4444', '#EF4444', '#F59E0B', '#10B981', '#10B981'],
  )

  // Subtle ambient glow intensity rising during Act 2 danger
  const glowOpacity = useTransform(smoothProgress, [0, 0.25, 0.44, 0.55, 0.8, 1], [0.22, 0.28, 0.62, 0.5, 0.26, 0.24])

  useMotionValueEvent(speedMotion, 'change', (latest) => {
    const rounded = Math.round(latest)
    setDisplaySpeed((prev) => (prev === rounded ? prev : rounded))
  })

  const actLabel = ACT_LABELS[activeAct] || ACT_LABELS[0]
  const isOverSafe = displaySpeed > V_SAFE_SPEED + 22

  return (
    <div
      className="pointer-events-none relative flex h-[126px] w-[228px] flex-col items-center justify-end rounded-[36px] border border-white/15 bg-black/45 px-3 pb-2.5 pt-1 shadow-[0_14px_40px_rgba(0,0,0,0.48)] backdrop-blur-xl"
      aria-label={`Dynamic speed HUD: ${displaySpeed} km/h, ${actLabel}`}
    >
      {/* Subtle reactive glow behind arc */}
      <motion.div
        aria-hidden="true"
        style={{ backgroundColor: arcColor, opacity: glowOpacity }}
        className="pointer-events-none absolute top-3 h-14 w-28 rounded-full blur-2xl"
      />

      {/* 220° Automotive SVG Arc Dial */}
      <svg
        width="180"
        height="112"
        viewBox="0 0 180 112"
        className="relative z-10 -mb-2 overflow-visible"
        aria-hidden="true"
      >
        {/* Background track */}
        <path
          d={TRACK_PATH}
          fill="none"
          stroke="rgba(255,255,255,0.14)"
          strokeWidth="6.5"
          strokeLinecap="round"
        />

        {/* Subtle radial ticks */}
        {TICKS.map((tick) => (
          <line
            key={tick.speed}
            x1={tick.x1}
            y1={tick.y1}
            x2={tick.x2}
            y2={tick.y2}
            stroke={tick.isMajor ? 'rgba(255,255,255,0.45)' : 'rgba(255,255,255,0.2)'}
            strokeWidth={tick.isMajor ? 1.4 : 0.9}
            strokeLinecap="round"
          />
        ))}

        {/* Soft glow duplicate arc */}
        <motion.path
          d={TRACK_PATH}
          fill="none"
          strokeWidth="11"
          strokeLinecap="round"
          style={{
            pathLength,
            stroke: arcColor,
            opacity: 0.25,
          }}
        />

        {/* Active animated progress arc */}
        <motion.path
          d={TRACK_PATH}
          fill="none"
          strokeWidth="6.5"
          strokeLinecap="round"
          style={{
            pathLength,
            stroke: arcColor,
          }}
        />

        {/* V_safe = 35 km/h marker tick */}
        <line
          x1={V_SAFE_INNER.x}
          y1={V_SAFE_INNER.y}
          x2={V_SAFE_OUTER.x}
          y2={V_SAFE_OUTER.y}
          stroke="#6EE7B7"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
        <text
          x={V_SAFE_LABEL.x - 10}
          y={V_SAFE_LABEL.y + 2}
          fill="rgba(209,250,229,0.9)"
          fontSize="7.5"
          fontWeight="600"
          textAnchor="end"
          style={{ fontFamily: 'Plus Jakarta Sans, sans-serif' }}
        >
          V_safe 35
        </text>

        {/* Rotating needle / indicator sweep (viewBox-safe pivot around CX, CY) */}
        <motion.g transform={needleTransform}>
          <line
            x1={CX}
            y1={CY - 30}
            x2={CX}
            y2={CY - RADIUS + 2}
            stroke="#FFFFFF"
            strokeWidth="2.2"
            strokeLinecap="round"
            opacity="0.95"
          />
          <circle cx={CX} cy={CY - RADIUS} r="2.6" fill="#FFFFFF" />
        </motion.g>
      </svg>

      {/* Center Digital Speed Readout (tabular-nums, NO monospace) */}
      <div className="pointer-events-none absolute top-[38px] z-20 flex flex-col items-center leading-none">
        <span
          className={`num-tab text-[30px] font-bold tracking-tight transition-colors duration-300 ${
            isOverSafe ? 'text-red-100' : 'text-white'
          }`}
        >
          {displaySpeed}
        </span>
        <span className="mt-0.5 text-[10px] font-medium tracking-wide text-white/65">
          km/h
        </span>
      </div>

      {/* Minimal Act Label Tucked at Base */}
      <span className="relative z-20 text-[10.5px] font-semibold tracking-wide text-white/85">
        {actLabel}
      </span>
    </div>
  )
}
