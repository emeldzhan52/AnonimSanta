"""API Mini App через httpx.AsyncClient поверх in-memory SQLite."""

import hashlib
import hmac
import json
import time
from collections.abc import AsyncIterator
from urllib.parse import urlencode

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.auth import InitDataError, validate_init_data
from app.config import Settings, get_settings
from app.db.models import Assignment, Participant, User
from app.db.session import get_session
from app.main import create_app
from app.services import repo
from app.services.draw import draw_game

TOKEN = "123456:TEST-TOKEN"
OWNER, BOB, VIKA, DIMA, STRANGER = 1, 2, 3, 4, 99
NAMES = {OWNER: "Оля", BOB: "Боря", VIKA: "Вика", DIMA: "Дима", STRANGER: "Чужой"}


def sign(fields: dict[str, str], token: str = TOKEN) -> str:
    """initData так, как её подписывает Telegram."""
    dcs = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    return urlencode({**fields, "hash": hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest()})


def init_data(user_id: int, auth_date: int | None = None, token: str = TOKEN, **extra: str) -> str:
    user = {"id": user_id, "first_name": NAMES.get(user_id, "Гость"), "username": f"u{user_id}"}
    fields = {
        "query_id": "AAH",
        "user": json.dumps(user, ensure_ascii=False, separators=(",", ":")),
        "auth_date": str(auth_date if auth_date is not None else int(time.time())),
        **extra,
    }
    return sign(fields, token)


def tma(user_id: int, **kw: object) -> dict[str, str]:
    return {"Authorization": f"tma {init_data(user_id, **kw)}"}


def make_settings(**kw: object) -> Settings:
    base = {"bot_token": TOKEN, "debug": False, "webapp_url": "https://santa.example/app"}
    return Settings(_env_file=None, **(base | kw))


async def make_client(factory: async_sessionmaker[AsyncSession], settings: Settings) -> AsyncClient:
    app = create_app(settings)

    async def session_override() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_settings] = lambda: settings
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.fixture
async def client(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    async with await make_client(session_factory, make_settings()) as c:
        yield c


async def setup_game(factory: async_sessionmaker[AsyncSession], drawn: bool) -> int:
    """Игра Оли с участниками Оля, Боря, Вика, Дима (Чужой — не в игре)."""
    async with factory() as s:
        for uid, name in NAMES.items():
            await repo.get_or_create_user(s, uid, name)
        game = await repo.create_game(s, OWNER, "Новый год 🎄")
        for uid in (OWNER, BOB, VIKA, DIMA):
            await repo.add_participant(s, game.id, uid)
        if drawn:
            await draw_game(s, game.id, OWNER)
        await s.commit()
        return game.id


async def recipient_of(factory: async_sessionmaker[AsyncSession], game_id: int, santa: int) -> int:
    async with factory() as s:
        return await s.scalar(
            select(Assignment.recipient_id).where(Assignment.game_id == game_id, Assignment.santa_id == santa)
        )


# --- validate_init_data ---


def test_valid_init_data() -> None:
    user = validate_init_data(init_data(BOB), TOKEN, 86400)
    assert (user.id, user.first_name, user.username) == (BOB, "Боря", "u2")


def test_extra_fields_are_signed_too() -> None:
    data = init_data(BOB, signature="abc", chat_type="private")
    assert validate_init_data(data, TOKEN, 86400).id == BOB


@pytest.mark.parametrize(
    "data",
    [
        init_data(BOB, token="999:OTHER"),  # подписано чужим токеном
        init_data(BOB).replace("u2", "u3"),  # подменили поле после подписи
        init_data(BOB).replace("%22id%22%3A2", "%22id%22%3A1"),  # подменили id
        init_data(BOB).rsplit("&hash=", 1)[0],  # нет hash
        init_data(BOB) + "0",  # испорченный hash
        "",
        "мусор",
    ],
)
def test_forged_init_data(data: str) -> None:
    with pytest.raises(InitDataError):
        validate_init_data(data, TOKEN, 86400)


def test_expired_init_data() -> None:
    old = int(time.time()) - 86400 - 10
    with pytest.raises(InitDataError, match="устарела"):
        validate_init_data(init_data(BOB, auth_date=old), TOKEN, 86400)


def test_almost_expired_init_data_is_ok() -> None:
    recent = int(time.time()) - 86400 + 60
    assert validate_init_data(init_data(BOB, auth_date=recent), TOKEN, 86400).id == BOB


def test_future_auth_date_rejected() -> None:
    with pytest.raises(InitDataError):
        validate_init_data(init_data(BOB, auth_date=int(time.time()) + 3600), TOKEN, 86400)


def test_empty_bot_token_rejects_everything() -> None:
    with pytest.raises(InitDataError):
        validate_init_data(sign({"auth_date": "1"}, token=""), "", 86400)


# --- авторизация на эндпоинтах ---


async def test_no_auth_header(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=False)
    assert (await client.get(f"/api/games/{game_id}")).status_code == 401


async def test_forged_signature_rejected(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=False)
    headers = {"Authorization": f"tma {init_data(BOB, token='999:OTHER')}"}
    assert (await client.get(f"/api/games/{game_id}", headers=headers)).status_code == 401


async def test_expired_auth_date_rejected(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=False)
    headers = tma(BOB, auth_date=int(time.time()) - 2 * 86400)
    assert (await client.get(f"/api/games/{game_id}", headers=headers)).status_code == 401


async def test_valid_tma_creates_user(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    response = await client.get("/api/games/1", headers=tma(777))
    assert response.status_code == 404  # игры нет, но пользователь авторизован
    async with session_factory() as s:
        user = await s.get(User, 777)
    assert user is not None and user.username == "u777"


async def test_debug_header_disabled_by_default(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=False)
    response = await client.get(f"/api/games/{game_id}", headers={"Authorization": f"debug {BOB}"})
    assert response.status_code == 401


async def test_debug_header_in_debug_mode(session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=False)
    async with await make_client(session_factory, make_settings(debug=True)) as c:
        ok = await c.get(f"/api/games/{game_id}", headers={"Authorization": f"debug {BOB}"})
        bad = await c.get(f"/api/games/{game_id}", headers={"Authorization": "debug abc"})
    assert ok.status_code == 200
    assert bad.status_code == 401
    async with session_factory() as s:
        assert (await s.get(User, BOB)).first_name == "Боря"  # существующего не переименовываем


# --- /api/games/{id} ---


async def test_get_game(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=False)
    response = await client.get(f"/api/games/{game_id}", headers=tma(BOB))
    assert response.status_code == 200
    assert response.json() == {
        "id": game_id,
        "title": "Новый год 🎄",
        "status": "registration",
        "is_owner": False,
        "participants_count": 4,
        "spun": False,
        "bot_username": None,
    }
    assert (await client.get(f"/api/games/{game_id}", headers=tma(OWNER))).json()["is_owner"] is True


async def test_game_exposes_bot_username(session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=False)
    async with await make_client(session_factory, make_settings(bot_username="@SantaBot")) as c:
        body = (await c.get(f"/api/games/{game_id}", headers=tma(BOB))).json()
    assert body["bot_username"] == "SantaBot"


async def test_foreign_game_forbidden(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=True)
    for method, path in [
        ("GET", ""),
        ("GET", "/wheel"),
        ("POST", "/spin"),
        ("GET", "/recipient"),
    ]:
        response = await client.request(method, f"/api/games/{game_id}{path}", headers=tma(STRANGER))
        assert response.status_code == 403, path


async def test_unknown_game(client: AsyncClient) -> None:
    assert (await client.get("/api/games/404", headers=tma(BOB))).status_code == 404


# --- колесо и вращение ---


async def test_before_draw_conflict(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=False)
    assert (await client.post(f"/api/games/{game_id}/spin", headers=tma(BOB))).status_code == 409
    assert (await client.get(f"/api/games/{game_id}/wheel", headers=tma(BOB))).status_code == 409
    async with session_factory() as s:
        spun = await s.scalar(select(Participant.spun_at).where(Participant.user_id == BOB))
    assert spun is None


async def test_wheel_excludes_self_and_is_stable(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=True)
    first = (await client.get(f"/api/games/{game_id}/wheel", headers=tma(BOB))).json()
    second = (await client.get(f"/api/games/{game_id}/wheel", headers=tma(BOB))).json()
    assert first == second == {"names": ["Оля", "Вика", "Дима"]}


async def test_spin_after_draw(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=True)
    expected = NAMES[await recipient_of(session_factory, game_id, BOB)]

    response = await client.post(f"/api/games/{game_id}/spin", headers=tma(BOB))
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"recipient_name", "target_index", "spun_at"}  # ничего лишнего
    wheel = (await client.get(f"/api/games/{game_id}/wheel", headers=tma(BOB))).json()["names"]
    assert body["recipient_name"] == expected
    assert wheel[body["target_index"]] == expected

    game = (await client.get(f"/api/games/{game_id}", headers=tma(BOB))).json()
    assert game["spun"] is True


async def test_spin_is_idempotent(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=True)
    first = await client.post(f"/api/games/{game_id}/spin", headers=tma(VIKA))
    second = await client.post(f"/api/games/{game_id}/spin", headers=tma(VIKA))
    assert first.status_code == second.status_code == 200
    assert first.json() == second.json()  # включая spun_at — он не перезаписывается


async def test_recipient(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=True)
    before = await client.get(f"/api/games/{game_id}/recipient", headers=tma(DIMA))
    assert before.status_code == 409

    spun = (await client.post(f"/api/games/{game_id}/spin", headers=tma(DIMA))).json()
    after = await client.get(f"/api/games/{game_id}/recipient", headers=tma(DIMA))
    assert after.status_code == 200
    assert after.json() == spun


async def test_everyone_gets_own_recipient(client: AsyncClient, session_factory) -> None:  # noqa: ANN001
    game_id = await setup_game(session_factory, drawn=True)
    for uid in (OWNER, BOB, VIKA, DIMA):
        body = (await client.post(f"/api/games/{game_id}/spin", headers=tma(uid))).json()
        assert body["recipient_name"] == NAMES[await recipient_of(session_factory, game_id, uid)]
        assert body["recipient_name"] != NAMES[uid]


# --- CORS ---


@pytest.mark.parametrize(
    ("origin", "allowed"),
    [
        ("https://santa.example", True),
        ("http://localhost:5173", True),
        ("https://evil.example", False),
    ],
)
async def test_cors(client: AsyncClient, origin: str, allowed: bool) -> None:
    response = await client.options(
        "/api/games/1",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization",
        },
    )
    assert (response.headers.get("access-control-allow-origin") == origin) is allowed
