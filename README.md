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
- Перед первым запуском и после новых миграций: `uv run alembic upgrade head`.
- API для Mini App: `GET /api/games/{id}`, `GET /api/games/{id}/wheel`, `POST /api/games/{id}/spin`, `GET /api/games/{id}/recipient`. Авторизация — заголовок `Authorization: tma <initData>`. Для проверки без Telegram поставь в `.env` `DEBUG=true` и шли `Authorization: debug <telegram_id>`, например:
  `curl -X POST -H "Authorization: debug 123" localhost:8000/api/games/1/spin`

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

Сборка, линтер и тесты: `npm run build`, `npm run lint`, `npm test`.

Страница ручной проверки колеса (только в dev): http://localhost:5173/?dev=wheel — можно задать число секторов (2–30), target_index, быстрый режим и падение запроса; в журнале видно, на каком секторе колесо реально остановилось.

Открыть Mini App в обычном браузере без Telegram:
1. В корневом `.env` поставь `DEBUG=true` и перезапусти backend.
2. `cp webapp/.env.example webapp/.env.local` и впиши `VITE_DEBUG_USER_ID=<твой Telegram ID>` (ID участника игры; узнать свой можно у @userinfobot).
3. Открой `http://localhost:5173/?game=<id игры>`.

## Открыть Mini App прямо из Telegram (туннель)

Telegram открывает Mini App только по HTTPS, поэтому локальный dev-сервер пробрасывается наружу туннелем.

1. Поставь [cloudflared](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/) (Windows: `winget install --id Cloudflare.cloudflared`, macOS: `brew install cloudflared`).
2. Запусти webapp: `cd webapp && npm run dev`.
3. В другом терминале: `cloudflared tunnel --url http://localhost:5173`. В выводе появится адрес вида `https://<слова>.trycloudflare.com` — открой его в браузере и проверь, что страница грузится.
4. Впиши этот адрес в корневой `.env`: `WEBAPP_URL=https://<слова>.trycloudflare.com` и перезапусти backend. Запросы `/api` пойдут через тот же туннель: Vite проксирует их на backend.
5. Проведи жеребьёвку в боте (`/new` → участники → «Закрыть регистрацию»). Кнопка «🎡 Крутить колесо» в сообщении бота откроет Mini App с нужной игрой.

Про BotFather: для кнопок в сообщениях бота настраивать ничего не нужно — адрес берётся из `WEBAPP_URL`. По желанию можно зарегистрировать Mini App (`/newapp` → выбрать бота → указать тот же HTTPS-адрес), тогда приложение будет открываться и прямой ссылкой `https://t.me/<бот>/<имя_приложения>?startapp=game_<id>`. Быстрый туннель `trycloudflare.com` выдаёт новый адрес при каждом запуске — после перезапуска обнови `WEBAPP_URL` (и адрес в BotFather, если регистрировала приложение). Постоянный адрес дадут именованный туннель cloudflared или деплой (этап 11).

## Ручная проверка бота в Telegram

Понадобятся токен бота и ещё два аккаунта Telegram (друзья или второй телефон): жеребьёвке нужно минимум 3 участника.

1. В [@BotFather](https://t.me/BotFather): `/newbot`, придумай имя и username, скопируй токен.
2. В корне репозитория `cp .env.example .env`, впиши `BOT_TOKEN=<токен>` и `BOT_USERNAME=<username без @>`.
3. `cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --reload`. В логе должно появиться `Start polling`.
4. Открой бота, нажми **Start** → «Привет! 🎅» и подсказка с командами. В меню бота появятся `/new` и `/my`.
5. `/new` → бот спросит название → отправь, например, «Новый год 🎄». Придёт ссылка `https://t.me/<бот>?start=join_…` и кнопки «👥 Участники», «🔒 Закрыть регистрацию».
6. Перешли ссылку двум другим аккаунтам. Каждый открывает её и жмёт **Start** → «Ты в игре „Новый год 🎄“! Жди жеребьёвку 🎄». Тебе приходит уведомление о каждом новом участнике.
7. Проверь крайние случаи: повторно открыть ссылку (→ «Ты уже в игре»), испорченная ссылка (→ «такой игры не нашлось»), «👥 Участники» от не-организатора (→ всплывающее «Это может только организатор»).
8. Пока участников меньше 3, «🔒 Закрыть регистрацию» покажет «нужно минимум 3».
9. С тремя участниками: «🔒 Закрыть регистрацию» → «Точно?» → «✅ Да, распределить». Каждый получает «Жеребьёвка готова! Крути колесо 🎡», а ты — отчёт «Сообщение получили 3 из 3». Можно заранее заблокировать бота у одного аккаунта: рассылка не упадёт, его имя будет в отчёте.
10. `/my` показывает игры и их статусы. Ссылка после закрытия отвечает «Регистрация уже закрыта 🔒».

Кнопка «🎡 Крутить колесо» появляется только если `WEBAPP_URL` начинается с `https://` (требование Telegram). С `http://localhost:5173` сообщение придёт без кнопки. Чтобы увидеть кнопку уже сейчас, запусти webapp и туннель `cloudflared tunnel --url http://localhost:5173`, а полученный `https://…trycloudflare.com` впиши в `WEBAPP_URL` (подробнее — этап 6).
