import { useCallback, useEffect, useState } from 'react'
import { ApiError, api, type Game, type Recipient } from './api'

export type Screen =
  | { kind: 'loading' }
  | { kind: 'waiting'; game: Game }
  | { kind: 'ready'; game: Game; names: string[] }
  | { kind: 'recipient'; game: Game; recipient: Recipient; justSpun: boolean }
  | { kind: 'error'; message: string; retryable: boolean }

function errorScreen(error: unknown): Screen {
  if (error instanceof ApiError) {
    switch (error.status) {
      case 401:
        return { kind: 'error', message: 'Открой приложение из Telegram — по кнопке в чате с ботом.', retryable: false }
      case 403:
        return { kind: 'error', message: 'Ты не участвуешь в этой игре 🤔', retryable: false }
      case 404:
        return { kind: 'error', message: 'Такой игры не нашлось 🤔', retryable: false }
    }
  }
  return { kind: 'error', message: 'Не получилось связаться с сервером. Попробуй ещё раз 🙏', retryable: true }
}

const NO_GAME: Screen = {
  kind: 'error',
  message: 'Не указана игра. Открой приложение по кнопке из бота.',
  retryable: false,
}

/** Решает, какой экран показать, по состоянию игры на сервере. */
async function fetchScreen(gameId: number): Promise<Screen> {
  try {
    const game = await api.getGame(gameId)
    if (game.status === 'registration') return { kind: 'waiting', game }
    if (game.spun) {
      return { kind: 'recipient', game, recipient: await api.getRecipient(gameId), justSpun: false }
    }
    const { names } = await api.getWheel(gameId)
    return { kind: 'ready', game, names }
  } catch (error) {
    return errorScreen(error)
  }
}

/** Загружает игру и управляет экранами. */
export function useGame(gameId: number | null) {
  const [screen, setScreen] = useState<Screen>(() => (gameId === null ? NO_GAME : { kind: 'loading' }))
  const [spinning, setSpinning] = useState(false)

  useEffect(() => {
    if (gameId === null) return
    let cancelled = false
    void fetchScreen(gameId).then((next) => {
      if (!cancelled) setScreen(next)
    })
    return () => {
      cancelled = true
    }
  }, [gameId])

  const reload = useCallback(async () => {
    if (gameId === null) return
    setScreen({ kind: 'loading' })
    setScreen(await fetchScreen(gameId))
  }, [gameId])

  /** Заглушка вращения: сразу показывает результат (колесо — этап 7). */
  const spin = useCallback(async () => {
    if (screen.kind !== 'ready' || spinning) return
    setSpinning(true)
    try {
      const recipient = await api.spin(screen.game.id)
      setScreen({ kind: 'recipient', game: { ...screen.game, spun: true }, recipient, justSpun: true })
    } catch (error) {
      setScreen(errorScreen(error))
    } finally {
      setSpinning(false)
    }
  }, [screen, spinning])

  return { screen, spinning, spin, reload }
}
