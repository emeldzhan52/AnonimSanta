import { lazy, Suspense, useMemo } from 'react'
import { api, ApiError, type Recipient } from './api'
import { celebrate } from './decor/celebrate'
import { Garland } from './decor/Garland'
import { Snow } from './decor/Snow'
import { Tree } from './decor/Tree'
import { useReducedMotion } from './decor/useReducedMotion'
import { RecipientCard } from './RecipientCard'
import { openWriteToRecipient, readGameId } from './telegram'
import { useGame } from './useGame'
import { SPIN_DURATION_MS, Wheel } from './wheel/Wheel'

const REDUCED_SPIN_MS = 2000
// Пауза между залпом конфетти и появлением открытки.
const REVEAL_DELAY_MS = 700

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
  const reduced = useReducedMotion()

  const botUsername = screen.kind === 'recipient' ? screen.game.bot_username : null

  const onWheelFinish = (recipient: Recipient) => {
    celebrate()
    if (reduced) showRecipient(recipient)
    else window.setTimeout(() => { showRecipient(recipient); }, REVEAL_DELAY_MS)
  }

  return (
    <>
      <Snow />
      <Garland />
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
          <Tree />
          <p className="lead">Санта ещё собирает участников…</p>
          <p>Жеребьёвка ещё не началась. Сейчас в игре: {screen.game.participants_count}.</p>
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
            onFinish={onWheelFinish}
            errorMessage={spinErrorMessage}
            durationMs={reduced ? REDUCED_SPIN_MS : SPIN_DURATION_MS}
          />
        </section>
      )}

      {screen.kind === 'recipient' && (
        <section className="screen">
          <h1>{screen.game.title}</h1>
          <RecipientCard name={screen.recipient.recipient_name} reveal={screen.justSpun && !reduced} />
          {botUsername ? (
            <button
              className="button"
              onClick={() => {
                openWriteToRecipient(botUsername, screen.game.id)
              }}
            >
              ✉️ Написать подопечному
            </button>
          ) : null}
          <p className="hint">Никому не говори! Переписка через бота анонимная 🤫</p>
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
    </>
  )
}
