// Клиент API backend. В dev запросы /api проксирует Vite (vite.config.ts).
import { getWebApp } from './telegram'

export type GameStatus = 'registration' | 'drawn' | 'finished'

export interface Game {
  id: number
  title: string
  status: GameStatus
  is_owner: boolean
  participants_count: number
  spun: boolean
  bot_username: string | null
}

export interface Wheel {
  names: string[]
}

export interface Recipient {
  recipient_name: string
  target_index: number
  spun_at: string
}

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** Заголовок авторизации: подписанная initData или, в dev вне Telegram, debug <id>. */
export function authorizationHeader(): string | null {
  const initData = getWebApp()?.initData
  if (initData) return `tma ${initData}`
  const debugId = import.meta.env.VITE_DEBUG_USER_ID
  if (import.meta.env.DEV && debugId) return `debug ${debugId}`
  return null
}

async function request<T>(method: 'GET' | 'POST', path: string): Promise<T> {
  const auth = authorizationHeader()
  if (!auth) throw new ApiError(401, 'Открой приложение из Telegram')
  const response = await fetch(`/api${path}`, {
    method,
    headers: { Authorization: auth },
  })
  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = (await response.json()) as { detail?: unknown }
      if (typeof body.detail === 'string') detail = body.detail
    } catch {
      // тело не JSON — оставляем statusText
    }
    throw new ApiError(response.status, detail)
  }
  return (await response.json()) as T
}

export const api = {
  getGame: (gameId: number) => request<Game>('GET', `/games/${gameId}`),
  getWheel: (gameId: number) => request<Wheel>('GET', `/games/${gameId}/wheel`),
  spin: (gameId: number) => request<Recipient>('POST', `/games/${gameId}/spin`),
  getRecipient: (gameId: number) => request<Recipient>('GET', `/games/${gameId}/recipient`),
}
