import confetti from 'canvas-confetti'
import { getWebApp } from '../telegram'
import { prefersReducedMotion } from './useReducedMotion'

const PALETTE = ['#D62839', '#1F7A4C', '#F4C430', '#F8FAFC']

/** Конфетти в цветах палитры (кроме reduced motion) и тактильное «успех». */
export function celebrate(): void {
  getWebApp()?.HapticFeedback.notificationOccurred('success')
  if (prefersReducedMotion()) return
  const base = { colors: PALETTE, disableForReducedMotion: true, zIndex: 50 }
  void confetti({ ...base, particleCount: 90, spread: 75, startVelocity: 45, origin: { y: 0.6 } })
  window.setTimeout(() => {
    void confetti({ ...base, particleCount: 50, angle: 60, spread: 60, origin: { x: 0, y: 0.7 } })
    void confetti({ ...base, particleCount: 50, angle: 120, spread: 60, origin: { x: 1, y: 0.7 } })
  }, 250)
  // «Снежинки» — белые круглые частицы, медленно падающие сверху.
  window.setTimeout(() => {
    void confetti({
      ...base,
      particleCount: 40,
      colors: ['#F8FAFC'],
      shapes: ['circle'],
      scalar: 0.8,
      gravity: 0.35,
      drift: 0.4,
      ticks: 300,
      startVelocity: 8,
      spread: 180,
      origin: { y: -0.1 },
    })
  }, 400)
}
