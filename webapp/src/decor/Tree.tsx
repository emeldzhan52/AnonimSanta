/** Ёлка для экрана ожидания (SVG, покачивается через CSS). */
export function Tree() {
  return (
    <svg className="tree sway" viewBox="0 0 120 150" width="150" height="188" aria-hidden="true">
      <path d="M60 4 l5 11 12 1 -9 8 3 12 -11-6 -11 6 3-12 -9-8 12-1z" fill="#F4C430" />
      <path d="M60 28 L88 62 H74 L98 92 H80 L106 124 H14 L40 92 H22 L46 62 H32 Z" fill="#1F7A4C" />
      <path d="M60 28 L88 62 H74 L98 92 H80 L106 124 H60 Z" fill="#000" opacity="0.12" />
      <rect x="52" y="124" width="16" height="16" rx="2" fill="#7a4a2a" />
      <g className="tree-lights">
        <circle cx="52" cy="56" r="4" fill="#D62839" />
        <circle cx="70" cy="78" r="4" fill="#F4C430" />
        <circle cx="44" cy="86" r="4" fill="#F8FAFC" />
        <circle cx="80" cy="108" r="4" fill="#D62839" />
        <circle cx="38" cy="114" r="4" fill="#F4C430" />
        <circle cx="60" cy="102" r="4" fill="#4FC3F7" />
      </g>
      <rect x="84" y="128" width="20" height="16" rx="2" fill="#D62839" />
      <rect x="92" y="128" width="4" height="16" fill="#F4C430" />
      <rect x="16" y="130" width="16" height="14" rx="2" fill="#F8FAFC" />
      <rect x="22" y="130" width="4" height="14" fill="#D62839" />
    </svg>
  )
}
