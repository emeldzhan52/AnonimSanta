# CLAUDE.md

Telegram-бот «Тайный Санта» с Mini App: организатор создаёт игру, участники вступают по ссылке, после закрытия регистрации каждый крутит колесо в Mini App и узнаёт подопечного; Санта и подопечный переписываются анонимно через бота. Подробности, модель данных, API и план по этапам: `PROJECT.md`.

## Структура

```
backend/                 Python 3.12, uv, pyproject.toml
  app/
    config.py            настройки (pydantic-settings, читает ../.env)
    main.py              FastAPI + бот (polling в dev) в одном процессе через lifespan
    db/                  модели SQLAlchemy 2 (async) и сессия
    bot/                 aiogram 3: роутеры (handlers.py), тексты (texts.py)
    api/                 роутеры FastAPI, все под префиксом /api
    services/            бизнес-логика
  tests/                 pytest + pytest-asyncio (asyncio_mode=auto), httpx
webapp/                  React + Vite + TypeScript (Mini App), прокси /api → :8000
.env.example             BOT_TOKEN, BOT_USERNAME, WEBAPP_URL, DATABASE_URL
```

## Команды

```bash
# backend
cd backend && uv sync
uv run uvicorn app.main:app --reload --port 8000
uv run pytest

# webapp
cd webapp && npm install
npm run dev
npm run build && npm run lint
```

## Правила

- Бизнес-логика только в `backend/app/services/`. Хендлеры бота и эндпоинты API лишь разбирают вход, вызывают сервисы и форматируют ответ.
- Весь код асинхронный: async SQLAlchemy (aiosqlite/asyncpg), async-хендлеры, без блокирующих вызовов.
- Тексты бота на русском и лежат в `bot/texts.py`.
- Никакие секреты не коммитить: токены только в `.env` (он в `.gitignore`), в репозитории только `.env.example`.
- Тесты не ходят в Telegram: апдейты прогоняются через `Dispatcher.feed_update` с фейковой сессией (см. `tests/test_bot.py`).
- Работаем по этапам из `PROJECT.md`, не забегая вперёд.
