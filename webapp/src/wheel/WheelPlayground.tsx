// Dev-страница ручной проверки колеса: /?dev=wheel
import { useState } from 'react'
import { MAX_SECTORS, MIN_SECTORS } from './wheelMath'
import { SPIN_DURATION_MS, Wheel } from './Wheel'

const SAMPLE_NAMES = [
  'Оля', 'Боря', 'Вика', 'Дима', 'Екатерина Великая', 'Жора', 'Зоя', 'Игорь', 'Ксения', 'Лёша',
  'Маша 🎄', 'Никита', 'Оксана', 'Пётр', 'Рита', 'Света', 'Тимофей Александрович', 'Ульяна', 'Фёдор', 'Христина',
  'Цезарь', 'Чарли', 'Шура', 'Эля', 'Юра', 'Яна', 'Аристарх', 'Богдана', 'Всеволод', 'Глафира',
]

interface FakeResult {
  target_index: number
}

export default function WheelPlayground() {
  const [n, setN] = useState(8)
  const [target, setTarget] = useState(3)
  const [fast, setFast] = useState(false)
  const [fail, setFail] = useState(false)
  const [log, setLog] = useState<string[]>([])
  const names = SAMPLE_NAMES.slice(0, n)
  const safeTarget = Math.min(target, n - 1)

  const onSpin = async (): Promise<FakeResult> => {
    await new Promise((r) => setTimeout(r, 300)) // имитация сети
    if (fail) throw new Error('Сервер недоступен (имитация)')
    return { target_index: safeTarget }
  }

  const onFinish = (result: FakeResult, landed: number) => {
    const ok = landed === result.target_index
    setLog((l) => [
      `${ok ? '✅' : '❌'} N=${n}: ждали ${result.target_index} («${names[result.target_index]}»), остановилось на ${landed} («${names[landed]}»)`,
      ...l,
    ])
  }

  return (
    <main className="app">
      <section className="screen playground">
        <h1>Проверка колеса</h1>
        <div className="controls">
          <label>
            Секторов (N): <b>{n}</b>
            <input
              type="range"
              min={MIN_SECTORS}
              max={MAX_SECTORS}
              value={n}
              data-testid="n"
              onChange={(e) => { setN(Number(e.target.value)); }}
            />
          </label>
          <label>
            target_index:
            <input
              type="number"
              min={0}
              max={n - 1}
              value={safeTarget}
              data-testid="target"
              onChange={(e) => { setTarget(Math.max(0, Math.min(n - 1, Number(e.target.value)))); }}
            />
          </label>
          <label>
            <input type="checkbox" checked={fast} data-testid="fast" onChange={(e) => { setFast(e.target.checked); }} /> быстро
            (0,6 с)
          </label>
          <label>
            <input type="checkbox" checked={fail} data-testid="fail" onChange={(e) => { setFail(e.target.checked); }} /> запрос
            падает
          </label>
        </div>
        {/* key: при смене N колесо создаётся заново */}
        <Wheel
          key={n}
          names={names}
          onSpin={onSpin}
          onFinish={onFinish}
          durationMs={fast ? 600 : SPIN_DURATION_MS}
          allowRespin
        />
        <ol className="log" data-testid="log">
          {log.map((line, i) => (
            <li key={log.length - i}>{line}</li>
          ))}
        </ol>
      </section>
    </main>
  )
}
