import { useSyncExternalStore } from 'react'

const QUERY = '(prefers-reduced-motion: reduce)'

function subscribe(onChange: () => void) {
  const mq = window.matchMedia(QUERY)
  mq.addEventListener('change', onChange)
  return () => { mq.removeEventListener('change', onChange); }
}

export function prefersReducedMotion(): boolean {
  return window.matchMedia(QUERY).matches
}

/** true, если пользователь просит меньше анимации (настройка ОС). */
export function useReducedMotion(): boolean {
  return useSyncExternalStore(subscribe, prefersReducedMotion, () => false)
}
