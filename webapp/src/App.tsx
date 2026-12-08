import { useEffect, useState } from 'react'

type Health = 'loading' | 'ok' | 'error'

// Заглушка Этапа 1: проверяет, что backend отвечает через dev-прокси.
export default function App() {
  const [health, setHealth] = useState<Health>('loading')

  useEffect(() => {
    fetch('/api/health')
      .then((res) => res.json())
      .then((data: { ok?: boolean }) => setHealth(data.ok ? 'ok' : 'error'))
      .catch(() => setHealth('error'))
  }, [])

  return (
    <main>
      <h1>Тайный Санта 🎅</h1>
      <p>
        {health === 'loading' && 'Проверяем связь с сервером…'}
        {health === 'ok' && 'Сервер на связи ✅'}
        {health === 'error' && 'Сервер недоступен ❌'}
      </p>
    </main>
  )
}
