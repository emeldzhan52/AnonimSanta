const BULB_COLORS = ['#D62839', '#F4C430', '#1F7A4C', '#4FC3F7', '#F8FAFC']
const BULBS = 16

/** Гирлянда вдоль верхнего края: провод-дуги и мерцающие лампочки (CSS-анимация). */
export function Garland() {
  return (
    <div className="garland" aria-hidden="true">
      <svg className="garland-wire" viewBox="0 0 160 12" preserveAspectRatio="none">
        <path
          d={Array.from({ length: BULBS }, (_, i) => `${i === 0 ? 'M0 2' : ''} Q${i * 10 + 5} 12 ${i * 10 + 10} 2`).join(' ')}
          fill="none"
          stroke="#2b3a2f"
          strokeWidth="1"
          vectorEffect="non-scaling-stroke"
        />
      </svg>
      <ul>
        {Array.from({ length: BULBS }, (_, i) => (
          <li
            key={i}
            style={{
              ['--bulb' as string]: BULB_COLORS[i % BULB_COLORS.length],
              animationDelay: `${(i * 0.37) % 2}s`,
            }}
          />
        ))}
      </ul>
    </div>
  )
}
