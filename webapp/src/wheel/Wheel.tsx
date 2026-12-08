import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { getWebApp } from '../telegram'
import './Wheel.css'
import {
  angleFromTransform,
  labelMetrics,
  MAX_SECTORS,
  MIN_SECTORS,
  planSpin,
  sectorAngle,
  sectorAtPointer,
  sectorColor,
  sectorPath,
  textColor,
  truncate,
  WHEEL_COLORS,
} from './wheelMath'

export const SPIN_EASING = 'cubic-bezier(0.17, 0.67, 0.12, 0.99)'
export const SPIN_DURATION_MS = 6000
const HAPTIC_MIN_INTERVAL_MS = 45

// Геометрия SVG (viewBox 400×400).
const SIZE = 400
const C = SIZE / 2
const RIM = 192
const RADIUS = 182
const TEXT_INNER = 82 // не заходить под звезду
const TEXT_OUTER = 172

export interface WheelProps<T extends { target_index: number }> {
  names: string[]
  /** Запрос к серверу; колесо начинает крутиться только после ответа. */
  onSpin: () => Promise<T>
  /** Вызывается после остановки. landedIndex — сектор, реально оказавшийся под указателем. */
  onFinish: (result: T, landedIndex: number) => void
  durationMs?: number
  /** Текст ошибки по исключению из onSpin. */
  errorMessage?: (error: unknown) => string
  /** Разрешить крутить снова после остановки (для dev-страницы). */
  allowRespin?: boolean
}

type Phase = 'idle' | 'requesting' | 'spinning' | 'done'

export function Wheel<T extends { target_index: number }>({
  names,
  onSpin,
  onFinish,
  durationMs = SPIN_DURATION_MS,
  errorMessage = () => 'Не получилось крутануть колесо 😔 Попробуй ещё раз',
  allowRespin = false,
}: WheelProps<T>) {
  const n = names.length
  const [rotation, setRotation] = useState(0)
  const [phase, setPhase] = useState<Phase>('idle')
  const [error, setError] = useState<string | null>(null)
  const discRef = useRef<HTMLDivElement>(null)
  const pointerRef = useRef<HTMLDivElement>(null)
  const resultRef = useRef<T | null>(null)
  const finishedRef = useRef(false)

  const metrics = useMemo(
    () => labelMetrics(Math.max(n, MIN_SECTORS), (TEXT_INNER + TEXT_OUTER) / 2, TEXT_OUTER - TEXT_INNER),
    [n],
  )

  const finish = useCallback(() => {
    if (finishedRef.current || resultRef.current === null) return
    finishedRef.current = true
    const actual = discRef.current ? angleFromTransform(getComputedStyle(discRef.current).transform) : null
    setPhase(allowRespin ? 'idle' : 'done')
    onFinish(resultRef.current, sectorAtPointer(actual ?? rotation, n))
  }, [allowRespin, n, onFinish, rotation])

  // Тики при прохождении секторов: тактильная отдача и подпрыгивание указателя.
  useEffect(() => {
    if (phase !== 'spinning') return
    const disc = discRef.current
    if (!disc) return
    let frame = 0
    let lastSector = -1
    let lastHaptic = 0
    const haptic = getWebApp()?.HapticFeedback
    const tick = () => {
      const angle = angleFromTransform(getComputedStyle(disc).transform)
      if (angle !== null) {
        const sector = sectorAtPointer(angle, n)
        if (sector !== lastSector) {
          if (lastSector !== -1) {
            const now = performance.now()
            if (now - lastHaptic >= HAPTIC_MIN_INTERVAL_MS) {
              lastHaptic = now
              haptic?.selectionChanged()
              bounce(pointerRef.current)
            }
          }
          lastSector = sector
        }
      }
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    // Подстраховка, если transitionend не придёт (вкладка в фоне и т.п.).
    const fallback = window.setTimeout(finish, durationMs + 400)
    return () => {
      cancelAnimationFrame(frame)
      window.clearTimeout(fallback)
    }
  }, [phase, n, durationMs, finish])

  const handleSpin = async () => {
    if (phase !== 'idle') return
    setError(null)
    setPhase('requesting')
    getWebApp()?.HapticFeedback.impactOccurred('medium')
    let result: T
    try {
      result = await onSpin()
      if (!Number.isInteger(result.target_index) || result.target_index < 0 || result.target_index >= n) {
        throw new RangeError('target_index вне колеса')
      }
    } catch (e) {
      setError(errorMessage(e))
      setPhase('idle')
      return
    }
    resultRef.current = result
    finishedRef.current = false
    setRotation(planSpin(rotation, n, result.target_index).rotation)
    setPhase('spinning')
  }

  if (n < MIN_SECTORS || n > MAX_SECTORS) {
    return <p className="wheel-error">Колесо рассчитано на {MIN_SECTORS}–{MAX_SECTORS} участников.</p>
  }

  const s = sectorAngle(n)
  const busy = phase !== 'idle'

  return (
    <div className="wheel">
      <div className="wheel-stage">
        <div className="wheel-pointer" ref={pointerRef} aria-hidden="true">
          <CandyPointer />
        </div>
        <div
          className="wheel-disc"
          ref={discRef}
          style={{
            transform: `rotate(${rotation}deg)`,
            transition: phase === 'spinning' ? `transform ${durationMs}ms ${SPIN_EASING}` : 'none',
          }}
          onTransitionEnd={(e) => {
            if (e.propertyName === 'transform' && phase === 'spinning') finish()
          }}
        >
          <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={`Колесо: ${names.join(', ')}`}>
            <circle cx={C} cy={C} r={RIM} fill={WHEEL_COLORS.gold} />
            {names.map((name, i) => {
              const fill = sectorColor(i, n)
              const mid = (i + 0.5) * s
              return (
                <g key={i}>
                  <path
                    d={sectorPath(C, C, RADIUS, i, n)}
                    fill={fill}
                    stroke={WHEEL_COLORS.gold}
                    strokeWidth={2}
                    strokeLinejoin="round"
                  />
                  <text
                    transform={`rotate(${mid - 90} ${C} ${C})`}
                    x={C + TEXT_OUTER}
                    y={C}
                    textAnchor="end"
                    dominantBaseline="central"
                    fill={textColor(fill)}
                    fontSize={metrics.fontSize}
                    fontWeight={700}
                  >
                    {truncate(name, metrics.maxChars)}
                  </text>
                </g>
              )
            })}
            {/* Золотые «заклёпки» по ободу на границах секторов */}
            {names.map((_, i) => {
              const a = (i * s * Math.PI) / 180
              return (
                <circle
                  key={`dot-${i}`}
                  cx={C + (RIM - 5) * Math.sin(a)}
                  cy={C - (RIM - 5) * Math.cos(a)}
                  r={3}
                  fill={WHEEL_COLORS.white}
                />
              )
            })}
          </svg>
        </div>
        <button
          className="wheel-star"
          onClick={() => void handleSpin()}
          disabled={busy}
          aria-busy={phase === 'requesting'}
        >
          <span>{phase === 'requesting' ? '…' : 'Крутить'}</span>
        </button>
      </div>
      <p className="wheel-error" role="alert" aria-live="polite">
        {error}
      </p>
    </div>
  )
}

function bounce(el: HTMLElement | null) {
  if (!el) return
  el.classList.remove('tick')
  el.getBoundingClientRect() // принудительный reflow перезапускает CSS-анимацию
  el.classList.add('tick')
}

/** Указатель-леденец: красно-белая полосатая карамель с «палочкой»-остриём вниз. */
function CandyPointer() {
  return (
    <svg viewBox="0 0 40 56" width="40" height="56">
      <defs>
        <pattern id="candy-stripes" width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect width="8" height="8" fill={WHEEL_COLORS.white} />
          <rect width="4" height="8" fill={WHEEL_COLORS.red} />
        </pattern>
      </defs>
      <path d="M20 54 L9 26 H31 Z" fill="url(#candy-stripes)" stroke={WHEEL_COLORS.gold} strokeWidth="2" strokeLinejoin="round" />
      <circle cx="20" cy="16" r="14" fill="url(#candy-stripes)" stroke={WHEEL_COLORS.gold} strokeWidth="2" />
      <circle cx="15" cy="11" r="3" fill="#fff" opacity="0.7" />
    </svg>
  )
}
