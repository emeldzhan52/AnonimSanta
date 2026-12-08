/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Telegram ID для заголовка «debug <id>» в dev вне Telegram (backend: DEBUG=true). */
  readonly VITE_DEBUG_USER_ID?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
