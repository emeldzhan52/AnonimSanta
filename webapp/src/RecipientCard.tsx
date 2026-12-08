interface Props {
  name: string
  /** true — сразу после вращения: открытка переворачивается; false — просто появляется. */
  reveal: boolean
}

/** Открытка с подопечным. Обратная сторона видна до переворота. */
export function RecipientCard({ name, reveal }: Props) {
  return (
    <div className={`postcard ${reveal ? 'flip-in' : 'pop-in'}`}>
      <div className="postcard-inner">
        <div className="postcard-face postcard-front">
          <p className="postcard-caption">Ты — Тайный Санта для…</p>
          <p className="postcard-name">{name}</p>
          <p className="postcard-emoji" aria-hidden="true">
            🎁
          </p>
        </div>
        <div className="postcard-face postcard-back" aria-hidden="true">
          <span>🎅</span>
        </div>
      </div>
    </div>
  )
}
