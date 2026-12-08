import { describe, expect, it } from 'vitest'
import {
  angleFromTransform,
  MAX_SECTORS,
  MIN_SECTORS,
  planSpin,
  sectorAtPointer,
  sectorColor,
  truncate,
} from './wheelMath'

function seeded(seed: number): () => number {
  // Простой LCG, чтобы прогоны были воспроизводимы.
  let x = seed
  return () => {
    x = (x * 1664525 + 1013904223) % 2 ** 32
    return x / 2 ** 32
  }
}

describe('planSpin', () => {
  it('всегда останавливается на target для 2…30 секторов', () => {
    const random = seeded(42)
    for (let n = MIN_SECTORS; n <= MAX_SECTORS; n++) {
      for (let target = 0; target < n; target++) {
        for (const start of [0, 137.5, 3600 + 12, -45]) {
          const plan = planSpin(start, n, target, random)
          expect(sectorAtPointer(plan.rotation, n)).toBe(target)
        }
      }
    }
  })

  it('крайние значения случайности тоже попадают в сектор', () => {
    for (const r of [0, 0.999999]) {
      for (let n = MIN_SECTORS; n <= MAX_SECTORS; n++) {
        const plan = planSpin(0, n, n - 1, () => r)
        expect(sectorAtPointer(plan.rotation, n)).toBe(n - 1)
      }
    }
  })

  it('делает 5–8 полных оборотов и крутит только вперёд', () => {
    const random = seeded(7)
    for (let i = 0; i < 500; i++) {
      const start = random() * 5000
      const plan = planSpin(start, 10, 3, random)
      expect(plan.turns).toBeGreaterThanOrEqual(5)
      expect(plan.turns).toBeLessThanOrEqual(8)
      expect(plan.rotation - start).toBeGreaterThanOrEqual(plan.turns * 360)
      expect(plan.rotation - start).toBeLessThan((plan.turns + 1) * 360)
    }
  })

  it('отклоняет неверные аргументы', () => {
    expect(() => planSpin(0, 1, 0)).toThrow()
    expect(() => planSpin(0, 5, 5)).toThrow()
    expect(() => planSpin(0, 5, -1)).toThrow()
  })
})

describe('sectorColor', () => {
  it('соседние сектора разного цвета, включая стык последнего и первого', () => {
    for (let n = MIN_SECTORS; n <= MAX_SECTORS; n++) {
      for (let i = 0; i < n; i++) {
        expect(sectorColor(i, n)).not.toBe(sectorColor((i + 1) % n, n))
      }
    }
  })
})

describe('truncate', () => {
  it('не трогает короткие имена', () => { expect(truncate('Оля', 10)).toBe('Оля'); })
  it('обрезает длинные с многоточием', () => { expect(truncate('Константинопольский', 8)).toBe('Констан…'); })
  it('не режет эмодзи пополам', () => { expect(truncate('👨‍👩‍👧‍👦👨‍👩‍👧‍👦👨‍👩‍👧‍👦', 2)).toBe('👨‍👩‍👧‍👦…'); })
})

describe('angleFromTransform', () => {
  it('читает угол из matrix()', () => {
    const rad = (30 * Math.PI) / 180
    const m = `matrix(${Math.cos(rad)}, ${Math.sin(rad)}, ${-Math.sin(rad)}, ${Math.cos(rad)}, 0, 0)`
    expect(angleFromTransform(m)).toBeCloseTo(30)
    expect(angleFromTransform('none')).toBeNull()
  })
})

describe('подписи на колесе', () => {
  it('длинные имена с эмодзи укладываются в сектор при 2…30 участниках', async () => {
    const { labelMetrics } = await import('./wheelMath')
    const name = 'Александра-Виктория 👩‍👩‍👧‍👦🎄 Константинопольская'
    for (let n = MIN_SECTORS; n <= MAX_SECTORS; n++) {
      const { fontSize, maxChars } = labelMetrics(n, 127, 90)
      const label = truncate(name, maxChars)
      const graphemes = [...new Intl.Segmenter('ru', { granularity: 'grapheme' }).segment(label)].length
      expect(graphemes).toBeLessThanOrEqual(maxChars)
      // ширина символа ≈ 0.6 кегля: подпись не длиннее отведённых 90 единиц
      expect(graphemes * fontSize * 0.6).toBeLessThanOrEqual(90 + fontSize)
      // высота строки не больше ширины сектора на середине подписи
      expect(fontSize).toBeLessThanOrEqual((2 * Math.PI * 127) / n)
    }
  })
})
