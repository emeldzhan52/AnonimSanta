import { lazy, Suspense, useMemo } from 'react'
import { api, ApiError } from './api'
import { readGameId } from './telegram'
import { useGame } from './useGame'
import { Wheel } from './wheel/Wheel'

// Dev-страница проверки колеса: /?dev=wheel (в продакшен-сборку не попадает).
const WheelPlayground = import.meta.env.DEV ? lazy(() => import('./wheel/WheelPlayground')) : null

function spinErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 409) return 'Жеребьёвка ещё не готова — обнови приложение чуть позже 🎄'
    if (error.status === 401 || error.status === 403) return 'Нет доступа к этой игре 🤔 Открой приложение из бота.'
  }
  return 'Не получилось крутануть колесо 😔 Проверь интернет и попробуй ещё раз'
}

export default function App() {
  if (WheelPlayground && new URLSearchParams(window.location.search).get('dev') === 'wheel') {
    return (
      <Suspense fallback={null}>
        <WheelPlayground />
      </Suspense>
    )
  }
  return <GameApp />
}

function GameApp() {
  const gameId = useMemo(() => readGameId(), [])
  const { screen, showRecipient, reload } = useGame(gameId)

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
          <p className="lead">Крути колесо и узнай, кому даришь подарок 🎁</p>
          <Wheel
            names={screen.names}
            onSpin={() => api.spin(screen.game.id)}
            onFinish={(recipient) => showRecipient(recipient)}
            errorMessage={spinErrorMessage}
          />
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
