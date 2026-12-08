"""Крайние случаи: гонки, перезапуск сервера, подделанные ID, пользователи без username,
длинные имена, глобальные обработчики ошибок."""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import texts
from app.bot.callbacks import GameAction
from app.config import get_settings
from app.db.models import Assignment, Base, Game, GameStatus
from app.db.session import get_session, make_engine
from app.main import create_app
from app.services import miniapp, repo
from app.services.draw import MIN_PARTICIPANTS, AlreadyDrawn, draw_game
from tests.fakes import alerts, callback_update
from tests.test_api import make_client, make_settings, sign, tma
from tests.test_bot import BOB, DIMA, OWNER, VIKA, Env, make_env


@pytest.fixture
async def file_db(tmp_path: Path) -> AsyncIterator[str]:
    """Файловая SQLite: в отличие от in-memory + StaticPool, у каждой сессии своё соединение,
    поэтому конкурентные транзакции действительно конкурируют."""
    url = f"sqlite+aiosqlite:///{tmp_path / 'santa.db'}"
    engine = make_engine(url)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
    yield url


async def seed_game(factory: async_sessionmaker[AsyncSession], n: int = 4, drawn: bool = False) -> int:
    async with factory() as s:
        for uid in range(1, n + 1):
            await repo.get_or_create_user(s, uid, f"U{uid}")
        game = await repo.create_game(s, 1, "Игра")
        for uid in range(1, n + 1):
            await repo.add_participant(s, game.id, uid)
        if drawn:
            await draw_game(s, game.id, 1)
        await s.commit()
        return game.id


# --- гонки ---


async def test_concurrent_draw_only_once(file_db: str) -> None:
    engine = make_engine(file_db)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    game_id = await seed_game(factory, n=6)

    async def attempt() -> str:
        async with factory() as s:
            try:
                await draw_game(s, game_id, 1)
                await asyncio.sleep(0.02)  # держим транзакцию открытой, чтобы вызовы пересеклись
                await s.commit()
                return "ok"
            except AlreadyDrawn:
                await s.rollback()
                return "already"

    results = await asyncio.gather(*(attempt() for _ in range(5)))
    assert sorted(results) == ["already"] * 4 + ["ok"]
    async with factory() as s:
        assert await s.scalar(select(func.count()).select_from(Assignment)) == 6
    await engine.dispose()


async def test_concurrent_spin_same_result(file_db: str) -> None:
    engine = make_engine(file_db)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    game_id = await seed_game(factory, drawn=True)

    async def spin() -> miniapp.SpinResult:
        async with factory() as s:
            result = await miniapp.spin(s, game_id, 2)
            await s.commit()
            return result

    results = await asyncio.gather(*(spin() for _ in range(5)))
    assert len(set(results)) == 1  # одно и то же имя, индекс и spun_at
    await engine.dispose()


async def test_double_confirm_in_bot_broadcasts_once(file_db: str) -> None:
    engine = make_engine(file_db)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    env = make_env(factory)
    game_id, code = await env.create_game()
    for user in (BOB, VIKA, DIMA):
        await env.send(user, f"/start join_{code}")
    env.tg.clear()

    data = f"g:cy:{game_id}"
    await asyncio.gather(*(env.dp.feed_update(env.bot, callback_update(OWNER, data)) for _ in range(3)))

    for user in (OWNER, BOB, VIKA, DIMA):
        ready = [m for m in env.tg.sent(user.id) if m.text == texts.draw_ready("Новый год 🎄")]
        assert len(ready) == 1, user.first_name
    await engine.dispose()


# --- перезапуск сервера между жеребьёвкой и вращением ---


async def test_restart_between_draw_and_spin(file_db: str) -> None:
    engine = make_engine(file_db)
    game_id = await seed_game(async_sessionmaker(engine, expire_on_commit=False), drawn=True)
    await engine.dispose()  # «сервер остановлен»

    engine = make_engine(file_db)  # «сервер запущен заново»
    factory = async_sessionmaker(engine, expire_on_commit=False)
    settings = make_settings()
    app = create_app(settings)

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: settings
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        game = (await client.get(f"/api/games/{game_id}", headers=tma(3))).json()
        assert game["status"] == "drawn"
        spun = await client.post(f"/api/games/{game_id}/spin", headers=tma(3))
        wheel = (await client.get(f"/api/games/{game_id}/wheel", headers=tma(3))).json()["names"]
    assert spun.status_code == 200
    assert wheel[spun.json()["target_index"]] == spun.json()["recipient_name"]
    await engine.dispose()


# --- подделанные ID ---


@pytest.mark.parametrize(
    ("path", "code"),
    [
        ("/api/games/abc", 422),
        ("/api/games/0", 422),
        ("/api/games/-5", 422),
        ("/api/games/1e3", 422),
        ("/api/games/99999999999999999999", 422),  # не должно ронять БД переполнением
        ("/api/games/2147483647", 404),
    ],
)
async def test_forged_game_id(session_factory, path: str, code: int) -> None:
    async with await make_client(session_factory, make_settings()) as client:
        assert (await client.get(path, headers=tma(2))).status_code == code


async def test_forged_callback_game_id_ignored(env_mem: Env) -> None:
    await env_mem.dp.feed_update(env_mem.bot, callback_update(OWNER, "g:cy:99999999999999999999"))
    assert env_mem.tg.sent() == []


# --- пользователь без username и длинные имена ---


async def test_user_without_username_via_init_data(session_factory) -> None:
    fields = {"user": json.dumps({"id": 31337, "first_name": "Безника"}), "auth_date": str(int(time.time()))}
    async with await make_client(session_factory, make_settings()) as client:
        response = await client.get("/api/games/1", headers={"Authorization": f"tma {sign(fields)}"})
    assert response.status_code == 404  # авторизован, игры просто нет
    async with session_factory() as s:
        user = await repo.get_user(s, 31337)
    assert user is not None and user.username is None


async def test_long_and_emoji_names_survive(session_factory) -> None:
    long_name = "Александра-Виктория 👩‍👩‍👧‍👦🎄" * 5
    async with session_factory() as s:
        await repo.get_or_create_user(s, 1, "Оля")
        await repo.get_or_create_user(s, 2, long_name[:256])
        await repo.get_or_create_user(s, 3, "🎅")
        await repo.get_or_create_user(s, 4, "Дима")
        game = await repo.create_game(s, 1, "Игра")
        for uid in (1, 2, 3, 4):
            await repo.add_participant(s, game.id, uid)
        await draw_game(s, game.id, 1)
        await s.commit()
        game_id = game.id
    async with await make_client(session_factory, make_settings()) as client:
        names = (await client.get(f"/api/games/{game_id}/wheel", headers=tma(1))).json()["names"]
    assert names == [long_name[:256], "🎅", "Дима"]  # обрезка — дело колеса на клиенте


async def test_participants_list_without_username(env_mem: Env) -> None:
    game_id, code = await env_mem.create_game()
    await env_mem.send(DIMA, f"/start join_{code}")  # у Димы нет username
    await env_mem.press(OWNER, GameAction.PARTICIPANTS, game_id)
    assert "2. Дима\n" in env_mem.tg.last_text(OWNER.id) + "\n"


@pytest.mark.parametrize("extra", [0, 1])
async def test_close_with_one_or_two(env_mem: Env, extra: int) -> None:
    game_id, code = await env_mem.create_game()
    if extra:
        await env_mem.send(BOB, f"/start join_{code}")
    env_mem.tg.clear()
    await env_mem.press(OWNER, GameAction.CLOSE, game_id)
    await env_mem.press(OWNER, GameAction.CLOSE_CONFIRM, game_id)  # и в обход «Точно?»
    assert alerts(env_mem.tg) == [texts.not_enough_participants(1 + extra, MIN_PARTICIPANTS)] * 2
    async with env_mem.factory() as s:
        assert (await s.get(Game, game_id)).status is GameStatus.REGISTRATION


# --- глобальные обработчики ошибок ---


async def test_bot_error_handler(env_mem: Env, monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    async def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("БД упала")

    monkeypatch.setattr("app.bot.handlers.my_games.list_user_games", boom)
    with caplog.at_level(logging.ERROR, logger="app.bot.errors"):
        await env_mem.send(BOB, "/my")
    assert env_mem.tg.last_text(BOB.id) == texts.INTERNAL_ERROR
    assert "БД упала" in caplog.text
    # бот продолжает работать
    await env_mem.send(BOB, "/start")
    assert env_mem.tg.last_text(BOB.id) == texts.START


async def test_api_error_handler(session_factory, monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    async def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("секретная деталь")

    monkeypatch.setattr("app.services.miniapp.get_game_view", boom)
    settings = make_settings()
    app = create_app(settings)

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: settings
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    with caplog.at_level(logging.ERROR):
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get("/api/games/1", headers=tma(2))
    assert response.status_code == 500
    assert response.json() == {"detail": "Внутренняя ошибка сервера"}
    assert "секретная деталь" not in response.text
    assert "секретная деталь" in caplog.text


@pytest.fixture
def env_mem(session_factory: async_sessionmaker[AsyncSession]) -> Env:
    return make_env(session_factory)
