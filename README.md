# 🎅 Тайный Санта: Telegram-бот с Mini App

Бот организует игру «Тайный Санта», а встроенное веб-приложение (Telegram Mini App) показывает колесо фортуны с подопечным. Полное описание и план по этапам: [PROJECT.md](PROJECT.md).

## Что нужно

- Python 3.12 и [uv](https://docs.astral.sh/uv/)
- Node.js 20+
- Токен бота от [@BotFather](https://t.me/BotFather)

## Настройка

```bash
cp .env.example .env   # и впиши BOT_TOKEN, BOT_USERNAME
```

## Backend (бот + API в одном процессе)

```bash
cd backend
uv sync                                   # создаст .venv и поставит зависимости
uv run alembic upgrade head               # создаст/обновит БД (по умолчанию backend/santa.db)
uv run uvicorn app.main:app --reload --port 8000
```

- API: http://localhost:8000/api/health → `{"ok": true}`, документация: http://localhost:8000/docs
- Бот работает через polling, если в `.env` задан `BOT_TOKEN`. Напиши ему `/start`, он ответит «Привет! 🎅».
- Без токена (или с `RUN_BOT=false`) запускается только API.

Без uv: `python3.12 -m venv .venv && source .venv/bin/activate && pip install -e . pytest pytest-asyncio httpx`, затем `uvicorn app.main:app --reload`.

Миграции (Alembic, async-движок, URL берётся из `DATABASE_URL`):

```bash
cd backend
uv run alembic revision --autogenerate -m "что изменилось"   # после правки app/db/models.py
uv run alembic upgrade head
uv run alembic downgrade -1
```

Тесты:

```bash
cd backend
uv run pytest
```

## Webapp (React + Vite + TypeScript)

```bash
cd webapp
npm install
npm run dev        # http://localhost:5173, запросы /api проксируются на :8000
```

Сборка и линтер: `npm run build`, `npm run lint`.
