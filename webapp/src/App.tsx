import { useMemo } from 'react'
import { readGameId } from './telegram'
import { useGame } from './useGame'

export default function App() {
  const gameId = useMemo(() => readGameId(), [])
  const { screen, spinning, spin, reload } = useGame(gameId)

  return (
    <main className="app">
      {screen.kind === 'loading' && (
        <section className="screen" aria-busy="true">
          <div className="emoji spin-slow">❄️</div>
          <p>Загружаем…</p>
        </section>
      )}

      {screen.kind === 'waiting' && (
        <section className="screen">
          <h1>{screen.game.title}</h1>
          <div className="emoji sway">🎄</div>
          <p className="lead">Жеребьёвка ещё не началась</p>
          <p>Санта ещё собирает участников… Сейчас в игре: {screen.game.participants_count}.</p>
          <p className="hint">Когда организатор закроет регистрацию, бот пришлёт сообщение.</p>
          <button className="button secondary" onClick={() => void reload()}>
            Обновить
          </button>
        </section>
      )}

      {screen.kind === 'ready' && (
        <section className="screen">
          <h1>{screen.game.title}</h1>
          <div className="wheel-stub" aria-label="Колесо (заглушка)">
            {screen.names.map((name, i) => (
              <span key={`${i}-${name}`}>{name}</span>
            ))}
          </div>
          <p className="lead">Готов крутить? 🎡</p>
          <button className="button" onClick={() => void spin()} disabled={spinning}>
            {spinning ? 'Крутим…' : 'Крутить'}
          </button>
        </section>
      )}

      {screen.kind === 'recipient' && (
        <section className="screen">
          <h1>{screen.game.title}</h1>
          <div className="card">
            <p>Ты — Тайный Санта для…</p>
            <p className="recipient">{screen.recipient.recipient_name}</p>
            <p className="emoji">🎁</p>
          </div>
          <p className="hint">Никому не говори! Писать подопечному можно будет через бота.</p>
        </section>
      )}

      {screen.kind === 'error' && (
        <section className="screen">
          <div className="emoji">😔</div>
          <p className="lead">{screen.message}</p>
          {screen.retryable && (
            <button className="button" onClick={() => void reload()}>
              Повторить
            </button>
          )}
        </section>
      )}
    </main>
  )
}
