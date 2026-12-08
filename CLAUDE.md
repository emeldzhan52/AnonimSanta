# CLAUDE.md

Telegram-бот «Тайный Санта» с Mini App: организатор создаёт игру, участники вступают по ссылке, после закрытия регистрации каждый крутит колесо в Mini App и узнаёт подопечного; Санта и подопечный переписываются анонимно через бота. Подробности, модель данных, API и исходный план: `PROJECT.md`. Все 12 этапов плана выполнены; дальнейшие идеи с оценкой сложности — `ROADMAP.md`.

## Структура

```
backend/                 Python 3.12, uv, pyproject.toml
  app/
    config.py            настройки (pydantic-settings, читает ../.env)
    main.py              FastAPI + бот в одном процессе через lifespan (polling в dev, webhook в проде)
    db/                  модели SQLAlchemy 2 (models.py) и движок/сессия (session.py)
    bot/                 aiogram 3: setup.py (диспетчер), handlers/ (роутеры), texts.py,
                         keyboards.py, callbacks.py, middlewares.py (сессия БД), broadcast.py,
                         webhook.py (POST /webhook, проверка secret_token, setWebhook с повторами)
    api/                 роутеры FastAPI под /api: auth.py (initData), games.py (Mini App), deps.py
    services/            бизнес-логика: repo.py (данные), draw.py (жеребьёвка), games.py (сценарии бота),
                         miniapp.py (логика Mini App),
                         chat.py (анонимная переписка: пары, лимиты, сохранение)
  alembic/               миграции (async env.py, render_as_batch для SQLite)
  tests/                 pytest + pytest-asyncio (asyncio_mode=auto), httpx;
                         test_e2e.py — сквозная игра на 5 человек (бот + API debug) и проверка утечек пар
  Dockerfile             multi-stage (uv → slim), пользователь santa; docker-entrypoint.sh: alembic upgrade head + uvicorn
webapp/                  React + Vite + TypeScript (Mini App), прокси /api → :8000
  src/telegram.ts        обёртка над window.Telegram.WebApp (telegram-web-app.js в index.html)
  src/api.ts             клиент API: «tma <initData>», в dev вне Telegram «debug <VITE_DEBUG_USER_ID>»
  src/useGame.ts         загрузка игры и выбор экрана; App.tsx — экраны-состояния
  src/wheel/             колесо: wheelMath.ts (геометрия, угол остановки; тесты vitest),
                         Wheel.tsx (SVG + CSS transform), WheelPlayground.tsx (/?dev=wheel, только dev)
  src/decor/             оформление: Snow (canvas, ≤60 снежинок), Garland, Tree, celebrate (конфетти + haptic),
                         useReducedMotion; RecipientCard.tsx — открытка с flip

webapp/Dockerfile        npm run build → образ caddy:2-alpine со статикой в /srv
deploy/Caddyfile         HTTPS по {$DOMAIN}, /api/* и /webhook → backend:8000, остальное — SPA
docker-compose.yml       прод: db (postgres, volume pgdata), backend (BOT_MODE=webhook), caddy (80/443)
.env.example             dev-переменные + прод (DOMAIN, ACME_EMAIL, POSTGRES_PASSWORD, WEBHOOK_SECRET)
```

## Команды

```bash
# backend
cd backend && uv sync
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "..."   # после правки моделей
uv run uvicorn app.main:app --reload --port 8000
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy app tests

# webapp
cd webapp && npm install
npm run dev
npm run typecheck && npm run lint && npm test && npm run build   # lint = eslint + oxlint

# прод (на сервере, нужен заполненный .env)
docker compose up -d --build
docker compose exec -T db pg_dump -U santa -Fc santa > backup.dump
```

## Правила

- Бизнес-логика только в `backend/app/services/`. Хендлеры бота и эндпоинты API лишь разбирают вход, вызывают сервисы и форматируют ответ.
- Весь код асинхронный: async SQLAlchemy (aiosqlite/asyncpg), async-хендлеры, без блокирующих вызовов.
- Функции сервисов делают `flush`, а не `commit`: транзакцией управляет вызывающий код (одна транзакция на апдейт бота или HTTP-запрос).
- Любое изменение моделей сопровождается миграцией Alembic; `tests/test_migrations.py` проверяет, что миграции совпадают с моделями.
- Ленивые связи в моделях выключены (`lazy="raise"`): нужные связи грузить явно через `selectinload`.
- Тексты бота на русском и лежат в `bot/texts.py`.
- Никакие секреты не коммитить: токены только в `.env` (он в `.gitignore`), в репозитории только `.env.example`.
- Тесты не ходят в Telegram: апдейты прогоняются через `Dispatcher.feed_update`, запросы перехватывает `tests/fakes.py::FakeTelegram` (см. `tests/test_bot.py`).
- Сессию БД и пользователя (`session`, `db_user`) хендлерам даёт `DbSessionMiddleware`; commit — после хендлера. Перед отправкой сообщений другим людям хендлер коммитит сам.
- Роутеры создаются функциями `build_router()` — один роутер нельзя подключить к двум диспетчерам.
- Пользовательский текст в сообщениях экранируется (`html.escape`), parse_mode — HTML.
- API Mini App авторизуется только через `Authorization: tma <initData>` (подпись HMAC, срок 24 ч). `debug <user_id>` работает лишь при `DEBUG=true` — в проде false.
- Анонимный чат: адресату — только `send_message` от бота или `copy_message`, никогда `forward_message`; данные отправителя в текст/кнопки не попадают (`tests/test_chat.py::test_recipient_never_sees_santa_identity`).
- Порядок роутеров важен: команды → `/cancel` (new_game) → FSM-ввод сообщений (`chat.build_input_router`) последним.
- API и бот никогда не отдают, кто чей Санта: пользователь видит только своего подопечного и имена участников, без ID.
- Тесты API: `create_app(settings)` + `dependency_overrides[get_session]`, initData подписывается в тесте (`tests/test_api.py::sign`).
- Любая анимация уважает `prefers-reduced-motion` (`useReducedMotion`): без снега и конфетти, колесо 2 с.
- Колесо — только визуализация: сектор остановки берётся из `target_index` ответа `/spin`, а не выбирается на клиенте.
- Перед коммитом зелёные: pytest, ruff, mypy (strict для app/), tsc, eslint (strictTypeChecked), vitest.
- TypeScript в webapp — 6.0: typescript-eslint пока не поддерживает TS 7. Не обновлять до 7, пока поддержка не появится.
- Ошибки: бот — `app/bot/errors.py::on_error` (лог + вежливый ответ), API — обработчик в `main.py` (500 без деталей). Логи — `app/logging_config.py`.
- ID игр из внешних источников (URL, callback_data) ограничены 1…2³¹−1 — подделка не должна ронять БД.
- Бот: `BOT_MODE=polling` в dev, `webhook` в проде. Webhook принимает апдейт только с верным `X-Telegram-Bot-Api-Secret-Token` (`hmac.compare_digest`), отвечает 200 сразу, обработка — в фоне (`BotRuntime`). При остановке webhook не удаляется.
- Uvicorn в контейнере — один воркер: бот и фоновые задачи живут в процессе. Не масштабировать backend репликами.
- Миграции применяет entrypoint контейнера при каждом старте; новые миграции должны работать и на SQLite, и на PostgreSQL.
- Новая функция, которая показывает пользователю что-то о других участниках, обязана пройти `tests/test_e2e.py` и дополнить его проверки утечек.
- Новые функции берём из `ROADMAP.md` по одной: модель + миграция → сервис + тесты → бот/API → Mini App.
