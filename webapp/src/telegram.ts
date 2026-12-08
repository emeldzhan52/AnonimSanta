// Обёртка над window.Telegram.WebApp (скрипт telegram-web-app.js подключён в index.html).
// Типизирована только используемая часть API: https://core.telegram.org/bots/webapps

const MAX_GAME_ID = 2 ** 31 - 1

export const COLORS = {
  nightTop: '#0B1D3A',
  nightBottom: '#1E3A6E',
} as const

type HexColor = `#${string}`

export interface TelegramWebApp {
  initData: string
  initDataUnsafe: { start_param?: string; user?: { id: number; first_name: string } }
  version: string
  platform: string
  colorScheme: 'light' | 'dark'
  isExpanded: boolean
  viewportHeight: number
  viewportStableHeight: number
  isVersionAtLeast(version: string): boolean
  ready(): void
  expand(): void
  close(): void
  openTelegramLink(url: string): void
  setHeaderColor(color: HexColor | 'bg_color' | 'secondary_bg_color'): void
  setBackgroundColor(color: HexColor | 'bg_color' | 'secondary_bg_color'): void
  setBottomBarColor?(color: HexColor | 'bg_color' | 'secondary_bg_color' | 'bottom_bar_bg_color'): void
  disableVerticalSwipes?(): void
  onEvent(event: 'viewportChanged', handler: (e: { isStateStable: boolean }) => void): void
  offEvent(event: 'viewportChanged', handler: (e: { isStateStable: boolean }) => void): void
  HapticFeedback: {
    impactOccurred(style: 'light' | 'medium' | 'heavy' | 'rigid' | 'soft'): void
    notificationOccurred(type: 'error' | 'success' | 'warning'): void
    selectionChanged(): void
  }
}

declare global {
  interface Window {
    Telegram?: { WebApp?: TelegramWebApp }
  }
}

/** WebApp, если скрипт загрузился. Вне Telegram объект есть, но initData пустая. */
export function getWebApp(): TelegramWebApp | undefined {
  return typeof window === 'undefined' ? undefined : window.Telegram?.WebApp
}

/** Открыто ли приложение внутри Telegram (есть подписанные данные). */
export function isInTelegram(): boolean {
  return Boolean(getWebApp()?.initData)
}

/** ready(), expand() и цвета под ночную палитру. Безопасно вызывать вне Telegram. */
export function initTelegram(): void {
  const tg = getWebApp()
  if (!tg) return
  tg.ready()
  tg.expand()
  // setHeaderColor с произвольным цветом и setBackgroundColor — с Bot API 6.1.
  if (tg.isVersionAtLeast('6.1')) {
    tg.setHeaderColor(COLORS.nightTop)
    tg.setBackgroundColor(COLORS.nightTop)
  }
  if (tg.isVersionAtLeast('7.10')) tg.setBottomBarColor?.(COLORS.nightBottom)
  // Свайп вниз не должен закрывать приложение, пока крутится колесо.
  if (tg.isVersionAtLeast('7.7')) tg.disableVerticalSwipes?.()
  syncViewportHeight(tg)
}

/**
 * Telegram сам выставляет CSS-переменную --tg-viewport-stable-height, но только внутри
 * клиента. Дублируем её в --app-height с запасным значением для браузера.
 */
function syncViewportHeight(tg: TelegramWebApp): void {
  const apply = () => {
    const h = tg.viewportStableHeight
    if (h > 0) document.documentElement.style.setProperty('--app-height', `${h}px`)
  }
  apply()
  tg.onEvent('viewportChanged', (e) => {
    if (e.isStateStable) apply()
  })
}

/**
 * ID игры: ?game=<id> в URL (так его передаёт кнопка бота) или start_param вида
 * game_<id> (если приложение открыто прямой ссылкой t.me/<bot>/<app>?startapp=game_<id>).
 */
export function readGameId(search: string = window.location.search): number | null {
  // Значение может быть подделано: принимаем только положительное целое в диапазоне INTEGER.
  const fromQuery = new URLSearchParams(search).get('game')
  const fromStart = getWebApp()?.initDataUnsafe.start_param?.match(/^game_(\d+)$/)?.[1]
  const raw = fromQuery ?? fromStart
  if (!raw || !/^\d+$/.test(raw)) return null
  const id = Number(raw)
  return Number.isSafeInteger(id) && id > 0 && id <= MAX_GAME_ID ? id : null
}

/**
 * Открывает чат с ботом и стартует переписку с подопечным (/start write_<id>),
 * затем закрывает Mini App. Вне Telegram — просто ссылка в новой вкладке.
 */
export function openWriteToRecipient(botUsername: string, gameId: number): void {
  const url = `https://t.me/${botUsername}?start=write_${gameId}`
  const tg = getWebApp()
  if (tg?.initData) {
    tg.openTelegramLink(url)
    tg.close()
  } else {
    window.open(url, '_blank', 'noopener')
  }
}
