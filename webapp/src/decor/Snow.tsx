import { useEffect, useRef } from 'react'
import { useReducedMotion } from './useReducedMotion'

const MAX_FLAKES = 60

interface Flake {
  x: number
  y: number
  r: number
  speed: number
  drift: number
  phase: number
  alpha: number
}

/**
 * Лёгкий снег на одном canvas: ≤60 снежинок, DPR ограничен 2,
 * анимация останавливается, когда вкладка скрыта, и при prefers-reduced-motion.
 */
export function Snow() {
  const ref = useRef<HTMLCanvasElement>(null)
  const reduced = useReducedMotion()

  useEffect(() => {
    const canvas = ref.current
    if (!canvas || reduced) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    let width = 0
    let height = 0
    let flakes: Flake[] = []
    const dpr = Math.min(window.devicePixelRatio || 1, 2)

    const makeFlake = (y?: number): Flake => ({
      x: Math.random() * width,
      y: y ?? Math.random() * height,
      r: 1 + Math.random() * 2.5,
      speed: 18 + Math.random() * 36, // px/с
      drift: 8 + Math.random() * 18,
      phase: Math.random() * Math.PI * 2,
      alpha: 0.5 + Math.random() * 0.5,
    })

    const resize = () => {
      width = canvas.clientWidth
      height = canvas.clientHeight
      canvas.width = Math.round(width * dpr)
      canvas.height = Math.round(height * dpr)
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      const count = Math.min(MAX_FLAKES, Math.round(width / 7))
      flakes = Array.from({ length: count }, () => makeFlake())
    }
    resize()
    window.addEventListener('resize', resize)

    let frame = 0
    let last = performance.now()
    const draw = (now: number) => {
      const dt = Math.min((now - last) / 1000, 0.05) // не прыгать после паузы
      last = now
      ctx.clearRect(0, 0, width, height)
      ctx.fillStyle = '#F8FAFC'
      for (const f of flakes) {
        f.y += f.speed * dt
        f.phase += dt
        const x = f.x + Math.sin(f.phase) * f.drift
        if (f.y - f.r > height) Object.assign(f, makeFlake(-f.r))
        ctx.globalAlpha = f.alpha
        ctx.beginPath()
        ctx.arc(x, f.y, f.r, 0, Math.PI * 2)
        ctx.fill()
      }
      ctx.globalAlpha = 1
      frame = requestAnimationFrame(draw)
    }

    const start = () => {
      cancelAnimationFrame(frame)
      last = performance.now()
      frame = requestAnimationFrame(draw)
    }
    const onVisibility = () => {
      if (document.hidden) cancelAnimationFrame(frame)
      else start()
    }
    document.addEventListener('visibilitychange', onVisibility)
    start()

    return () => {
      cancelAnimationFrame(frame)
      window.removeEventListener('resize', resize)
      document.removeEventListener('visibilitychange', onVisibility)
    }
  }, [reduced])

  if (reduced) return null
  return <canvas ref={ref} className="snow" aria-hidden="true" />
}
