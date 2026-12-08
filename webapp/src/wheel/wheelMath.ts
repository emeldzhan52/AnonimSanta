// Геометрия колеса. Углы — в градусах, по часовой стрелке от верха (12 часов),
// указатель неподвижен наверху. Сектор i занимает [i·s, (i+1)·s), s = 360 / n.

export const MIN_SECTORS = 2
export const MAX_SECTORS = 30

export const WHEEL_COLORS = {
  red: '#D62839',
  green: '#1F7A4C',
  white: '#F8FAFC',
  gold: '#F4C430',
  night: '#0B1D3A',
} as const

export function sectorAngle(n: number): number {
  return 360 / n
}

/** Остаток от деления в диапазоне [0, m). */
export function mod(x: number, m: number): number {
  return ((x % m) + m) % m
}

/** Индекс сектора под указателем при повороте колеса на rotation градусов. */
export function sectorAtPointer(rotation: number, n: number): number {
  // Под указателем (угол 0) оказывается точка колеса с исходным углом −rotation.
  return Math.floor(mod(-rotation, 360) / sectorAngle(n)) % n
}

export interface SpinPlan {
  /** Абсолютный угол поворота, на котором колесо остановится. */
  rotation: number
  /** Полных оборотов сверх выравнивания. */
  turns: number
}

/**
 * Угол остановки: от текущего положения — несколько полных оборотов (minTurns…maxTurns)
 * плюс угол, при котором сектор target окажется под указателем, плюс случайный сдвиг
 * внутри сектора (не ближе jitterMargin·s к его краям, чтобы не было спорных остановок).
 */
export function planSpin(
  currentRotation: number,
  n: number,
  target: number,
  random: () => number = Math.random,
  { minTurns = 5, maxTurns = 8, jitterMargin = 0.15 } = {},
): SpinPlan {
  if (!Number.isInteger(n) || n < MIN_SECTORS) throw new RangeError(`Нужно минимум ${MIN_SECTORS} сектора`)
  if (!Number.isInteger(target) || target < 0 || target >= n) throw new RangeError('target вне колеса')

  const s = sectorAngle(n)
  const turns = minTurns + Math.floor(random() * (maxTurns - minTurns + 1))
  // Точка внутри сектора: доля от jitterMargin до 1 − jitterMargin.
  const within = jitterMargin + random() * (1 - 2 * jitterMargin)
  const targetPoint = (target + within) * s
  // Нужно: targetPoint + rotation ≡ 0 (mod 360).
  const alignment = mod(-targetPoint - currentRotation, 360)
  return { rotation: currentRotation + turns * 360 + alignment, turns }
}

/** Цвет сектора: красный / зелёный / белый по кругу, без двух одинаковых соседей на стыке. */
export function sectorColor(index: number, n: number): string {
  const cycle = [WHEEL_COLORS.red, WHEEL_COLORS.green, WHEEL_COLORS.white]
  if (n % 3 === 1 && index === n - 1 && n > 1) return WHEEL_COLORS.green
  return cycle[index % 3]
}

export function textColor(background: string): string {
  return background === WHEEL_COLORS.white ? WHEEL_COLORS.night : WHEEL_COLORS.white
}

/** Точка на окружности радиуса r для угла angle (от верха по часовой). */
export function polar(cx: number, cy: number, r: number, angle: number): [number, number] {
  const rad = (angle * Math.PI) / 180
  return [cx + r * Math.sin(rad), cy - r * Math.cos(rad)]
}

export function sectorPath(cx: number, cy: number, r: number, i: number, n: number): string {
  const s = sectorAngle(n)
  const [x0, y0] = polar(cx, cy, r, i * s)
  const [x1, y1] = polar(cx, cy, r, (i + 1) * s)
  const largeArc = s > 180 ? 1 : 0
  const f = (v: number) => v.toFixed(3)
  return `M ${f(cx)} ${f(cy)} L ${f(x0)} ${f(y0)} A ${r} ${r} 0 ${largeArc} 1 ${f(x1)} ${f(y1)} Z`
}

/** Обрезает имя до maxChars символов (по графемам, чтобы не резать эмодзи) с многоточием. */
export function truncate(name: string, maxChars: number): string {
  const graphemes = [...new Intl.Segmenter('ru', { granularity: 'grapheme' }).segment(name.trim())].map(
    (g) => g.segment,
  )
  if (graphemes.length <= maxChars) return graphemes.join('')
  return graphemes.slice(0, Math.max(1, maxChars - 1)).join('') + '…'
}

/** Размер шрифта и лимит символов для подписи вдоль радиуса. */
export function labelMetrics(n: number, textRadius: number, textLength: number) {
  const arcAtText = (2 * Math.PI * textRadius) / n
  const fontSize = Math.max(9, Math.min(18, arcAtText * 0.5))
  const maxChars = Math.max(3, Math.floor(textLength / (fontSize * 0.6)))
  return { fontSize, maxChars }
}

/** Угол поворота элемента (0…360) из CSS transform (matrix(a, b, …)). */
export function angleFromTransform(transform: string): number | null {
  const m = transform.match(/^matrix\(([^)]+)\)$/)
  if (!m) return null
  const [a, b] = m[1].split(',').map(Number)
  return mod((Math.atan2(b, a) * 180) / Math.PI, 360)
}
