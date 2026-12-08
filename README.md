# 🎅 Тайный Санта: Telegram-бот с Mini App

Бот организует игру «Тайный Санта», а встроенное веб-приложение (Telegram Mini App) показывает колесо фортуны с подопечным. Полное описание и исходный план по этапам: [PROJECT.md](PROJECT.md). Что можно добавить дальше: [ROADMAP.md](ROADMAP.md).

## Как это работает

1. **Организатор** пишет боту `/new`, вводит название и получает ссылку-приглашение `t.me/<бот>?start=join_<код>`.
2. **Участники** открывают ссылку и жмут Start; организатору приходит уведомление о каждом. Список — кнопкой «👥 Участники».
3. Организатор жмёт «🔒 Закрыть регистрацию» (нужно минимум 4 участника). Сервер сразу строит распределение — один случайный цикл (никто не дарит себе, нет взаимных пар) — и рассылает всем «Жеребьёвка готова! Крути колесо 🎡».
4. **Каждый** открывает Mini App, крутит колесо с именами остальных участников и видит открытку с подопечным. Колесо — только визуализация: результат известен серверу заранее, повторное вращение ничего не меняет.
5. **Анонимная переписка**: Санта пишет подопечному (`/write` или кнопка), подопечный отвечает Санте (`/reply` или «↩️ Ответить»). Бот пересылает текст, фото и стикеры от своего имени, без «Переслано от».

Другие команды: `/my` — мои игры, `/cancel` — отменить ввод, `/start` — помощь.

### Анонимность

- API отдаёт пользователю только его игру, имена участников (без ID и username) и его собственного подопечного. Ни один эндпоинт не отвечает, кто чей Санта.
- Сообщения в анонимном чате уходят через `send_message`/`copy_message` от имени бота; имя, username и ID отправителя адресату не передаются, в кнопках только номер игры.
- Это проверяет сквозной тест `backend/tests/test_e2e.py`: игра на 5 человек от `/new` до переписки, после которого все ответы API и все сообщения бота проверяются на ID, имя и username Санты каждого участника.
- Поэтому минимум — **4 участника**: при трёх каждый вычислил бы своего Санту логически (это единственный, кто не ты и не твой подопечный). При четырёх остаётся двое подозреваемых, дальше — больше.
- Кто чей Санта знает только база данных: доступ к серверу и бэкапам = доступ к парам.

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

Тесты и линтеры:

```bash
cd backend
uv run pytest                      # все тесты (in-memory SQLite, без Telegram)
uv run pytest tests/test_e2e.py -v # только сквозной сценарий: игра на 5 человек + проверка утечек
uv run ruff check . && uv run ruff format --check . && uv run mypy app tests
```

Уровень логов — `LOG_LEVEL` в `.env` (по умолчанию `INFO`).

## Webapp (React + Vite + TypeScript)

```bash
cd webapp
npm install
npm run dev        # http://localhost:5173, запросы /api проксируются на :8000
```

Проверки: `npm run typecheck` (tsc), `npm run lint` (eslint + oxlint), `npm test` (vitest), `npm run build`.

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

Про BotFather: для кнопок в сообщениях бота настраивать ничего не нужно — адрес берётся из `WEBAPP_URL`. По желанию можно зарегистрировать Mini App (`/newapp` → выбрать бота → указать тот же HTTPS-адрес), тогда приложение будет открываться и прямой ссылкой `https://t.me/<бот>/<имя_приложения>?startapp=game_<id>`. Быстрый туннель `trycloudflare.com` выдаёт новый адрес при каждом запуске — после перезапуска обнови `WEBAPP_URL` (и адрес в BotFather, если регистрировала приложение). Постоянный адрес дадут именованный туннель cloudflared или продакшен-деплой (см. ниже).

## Ручная проверка бота в Telegram

Понадобятся токен бота и ещё три аккаунта Telegram (друзья или второй телефон): жеребьёвке нужно минимум 4 участника.

1. В [@BotFather](https://t.me/BotFather): `/newbot`, придумай имя и username, скопируй токен.
2. В корне репозитория `cp .env.example .env`, впиши `BOT_TOKEN=<токен>` и `BOT_USERNAME=<username без @>`.
3. `cd backend && uv sync && uv run alembic upgrade head && uv run uvicorn app.main:app --reload`. В логе должно появиться `Start polling`.
4. Открой бота, нажми **Start** → «Привет! 🎅» и подсказка с командами. В меню бота появятся `/new` и `/my`.
5. `/new` → бот спросит название → отправь, например, «Новый год 🎄». Придёт ссылка `https://t.me/<бот>?start=join_…` и кнопки «👥 Участники», «🔒 Закрыть регистрацию».
6. Перешли ссылку трём другим аккаунтам. Каждый открывает её и жмёт **Start** → «Ты в игре „Новый год 🎄“! Жди жеребьёвку 🎄». Тебе приходит уведомление о каждом новом участнике.
7. Проверь крайние случаи: повторно открыть ссылку (→ «Ты уже в игре»), испорченная ссылка (→ «такой игры не нашлось»), «👥 Участники» от не-организатора (→ всплывающее «Это может только организатор»).
8. Пока участников меньше 4, «🔒 Закрыть регистрацию» покажет «нужно минимум 4».
9. С четырьмя участниками: «🔒 Закрыть регистрацию» → «Точно?» → «✅ Да, распределить». Каждый получает «Жеребьёвка готова! Крути колесо 🎡», а ты — отчёт «Сообщение получили 4 из 4». Можно заранее заблокировать бота у одного аккаунта: рассылка не упадёт, его имя будет в отчёте.
10. `/my` показывает игры и их статусы. Ссылка после закрытия отвечает «Регистрация уже закрыта 🔒».

Кнопка «🎡 Крутить колесо» появляется только если `WEBAPP_URL` начинается с `https://` (требование Telegram). С `http://localhost:5173` сообщение придёт без кнопки. Чтобы увидеть кнопку при локальной разработке, запусти webapp и туннель `cloudflared tunnel --url http://localhost:5173`, а полученный `https://…trycloudflare.com` впиши в `WEBAPP_URL` (подробнее — в разделе про туннель).

## Ручная проверка анонимного чата (два аккаунта)

Нужна игра с проведённой жеребьёвкой (см. «Ручная проверка бота»): минимум 4 участника, например ты (аккаунт А) и три друга (Б, В и Г).

1. Узнай, кто чей Санта: каждый открывает колесо из сообщения «Жеребьёвка готова» (или пишет боту `/write` — переписка доступна и без колеса). Допустим, А — Санта для Б.
2. **А → Б.** А жмёт «✉️ Написать подопечному» (в сообщении о жеребьёвке, в `/my`, командой `/write` или кнопкой на открытке в Mini App) и отправляет текст. Б получает «🎅 Твой Тайный Санта пишет: …» с кнопкой «↩️ Ответить». Убедись, что нигде нет имени, username или ссылки на профиль А, и сообщение не помечено «Переслано от».
3. **Б → А.** Б жмёт «↩️ Ответить» и пишет ответ. А получает «🎁 Ответ от подопечного: …».
4. **Фото и стикеры.** А отправляет фото с подписью и стикер — Б получает их без пометки о пересылке, с заголовком от Санты.
5. **Лимиты.** Отправь два сообщения подряд быстрее чем за 3 секунды → «Не так быстро ❄️». Сообщение длиннее 1000 символов → «Слишком длинно».
6. **Несколько игр.** Если ты в двух играх после жеребьёвки, `/write` сначала спросит «В какой игре?».
7. `/cancel` во время ввода отменяет отправку.

Для кнопки «✉️ Написать подопечному» на открытке в Mini App должен быть задан `BOT_USERNAME` в `.env`.

## Продакшен: VPS + Docker

В проде всё работает в трёх контейнерах (`docker-compose.yml`):

- **caddy** — сам получает и продлевает HTTPS-сертификат Let's Encrypt для домена, раздаёт собранную Mini App (статика) и проксирует `/api` и `/webhook` на backend;
- **backend** — бот и API в одном процессе; при старте контейнера применяет миграции Alembic (`alembic upgrade head`), бот получает апдейты через **webhook** с секретным токеном;
- **db** — PostgreSQL 17, данные в docker volume `pgdata` (переживают перезапуск и пересборку).

Режим бота переключается переменной `BOT_MODE`: `polling` (по умолчанию, для разработки) или `webhook` (в `docker-compose.yml` задан всегда). В webhook-режиме бот при старте вызывает `setWebhook` с `secret_token=WEBHOOK_SECRET`, и backend отвечает 401 на любой запрос к `/webhook` без правильного заголовка `X-Telegram-Bot-Api-Secret-Token`.

### 1. Какой VPS взять

Боту хватит самого маленького тарифа: **1 vCPU, 1 ГБ RAM, 10–20 ГБ диска**, Ubuntu 24.04 LTS. Подойдёт любой провайдер с публичным IPv4 (Hetzner, DigitalOcean, Timeweb Cloud, Selectel и т. п.). Лучше выбрать дата-центр в Европе (Нидерланды, Германия, Финляндия): серверу нужен стабильный доступ к `api.telegram.org`.

Подключись к серверу и поставь Docker (вместе с ним ставится `docker compose`):

```bash
ssh root@<IP-сервера>
curl -fsSL https://get.docker.com | sh
# файрвол: открыть только SSH и веб
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443 && ufw --force enable
```

### 2. Направить домен на сервер

Купи домен (или возьми поддомен своего) и в панели DNS у регистратора добавь запись:

| Тип | Имя | Значение |
|-----|-----|----------|
| A | `santa` (или `@` для корня) | IPv4 сервера |

Проверь, что запись разошлась (может занять от минут до пары часов): `ping santa.example.com` должен показывать IP сервера. Пока домен не смотрит на сервер, Caddy не получит сертификат. Порты 80 и 443 должны быть открыты.

### 3. Заполнить .env

```bash
git clone https://github.com/emeldzhan52/anonimsanta.git && cd anonimsanta
cp .env.example .env
openssl rand -hex 24   # → POSTGRES_PASSWORD
openssl rand -hex 32   # → WEBHOOK_SECRET
nano .env
chmod 600 .env
```

Для прода в `.env` обязательны:

| Переменная | Что вписать |
|------------|-------------|
| `BOT_TOKEN` | токен от @BotFather |
| `BOT_USERNAME` | username бота без `@` |
| `DOMAIN` | домен из шага 2, без `https://`, например `santa.example.com` |
| `ACME_EMAIL` | твоя почта для Let's Encrypt |
| `POSTGRES_PASSWORD` | результат `openssl rand -hex 24` (только буквы и цифры: пароль подставляется в URL базы) |
| `WEBHOOK_SECRET` | результат `openssl rand -hex 32` |

`BOT_MODE`, `WEBAPP_URL`, `DATABASE_URL` и `DEBUG` в проде можно не трогать: `docker-compose.yml` сам задаёт webhook, `https://<DOMAIN>`, PostgreSQL и `DEBUG=false`.

### 4. Запустить

```bash
docker compose up -d --build
docker compose ps                 # все три сервиса Up, backend — (healthy)
docker compose logs -f backend    # «Running upgrade … » и «Webhook установлен: https://…/webhook»
curl https://santa.example.com/api/health   # {"ok":true}
```

Проверить, что Telegram видит webhook (токен подставь свой, никому не показывай вывод с токеном):

```bash
curl "https://api.telegram.org/bot<BOT_TOKEN>/getWebhookInfo"
# url должен быть https://santa.example.com/webhook, last_error_message — пустым
```

Обновление до новой версии кода: `git pull && docker compose up -d --build` (миграции применятся сами при старте backend).

> **Один токен — один режим.** Пока у бота стоит webhook, polling с тем же токеном не работает (Telegram отвечает 409 Conflict). Для разработки на своём компьютере заведи в @BotFather отдельного тестового бота и пропиши его токен в локальный `.env`.

### 5. Прописать Mini App в BotFather

Бот сам подставляет адрес Mini App (`https://<DOMAIN>/?game=<id>`) в кнопку «🎡 Крутить колесо», поэтому для игры этого достаточно. Чтобы Mini App была привязана к боту и в Telegram (ссылки вида `t.me/<BOT_USERNAME>?startapp=game_<id>` открывают колесо нужной игры), пропиши её адрес:

1. В @BotFather: `/mybots` → выбери бота → **Bot Settings** → **Configure Mini App** → **Enable Mini App**.
2. Пришли адрес `https://santa.example.com` (твой `DOMAIN`, обязательно с `https://`).

Кнопку меню (**Menu Button**) на Mini App ставить не нужно: без номера игры приложение покажет «Не указана игра. Открой приложение по кнопке из бота».

### 6. Бэкап базы

Сделать дамп (сжатый формат PostgreSQL):

```bash
mkdir -p ~/backups
docker compose exec -T db pg_dump -U santa -Fc santa > ~/backups/santa-$(date +%F).dump
```

Автоматически каждую ночь в 03:00 с хранением 14 дней (`crontab -e`, путь к проекту поправь):

```cron
0 3 * * * cd /root/anonimsanta && docker compose exec -T db pg_dump -U santa -Fc santa > /root/backups/santa-$(date +\%F).dump && find /root/backups -name 'santa-*.dump' -mtime +14 -delete
```

Скачать бэкап к себе на компьютер (бэкап на том же сервере не спасёт, если пропадёт сервер):

```bash
scp root@<IP-сервера>:~/backups/santa-2026-12-24.dump .
```

Восстановить из дампа (перезапишет текущие данные):

```bash
docker compose stop backend
docker compose exec -T db pg_restore -U santa -d santa --clean --if-exists < ~/backups/santa-2026-12-24.dump
docker compose start backend
```

Полезное: `docker compose logs -f` (логи всех сервисов), `docker compose restart backend`, `docker compose down` (остановить; данные в volume сохранятся). **Не** запускай `docker compose down -v` — флаг `-v` удаляет volume с базой.
