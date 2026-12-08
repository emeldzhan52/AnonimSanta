"""Анонимная переписка: сервис и сценарии бота."""

import json
from datetime import UTC, datetime, timedelta

import pytest
from aiogram.methods import CopyMessage, SendMessage
from aiogram.types import PhotoSize, Sticker, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import texts
from app.bot.callbacks import ChatCallback, ChatTarget
from app.db.models import Assignment, Message, MessageDirection
from app.services import chat, repo
from app.services.draw import draw_game
from tests.fakes import callback_update, content_update, tg_user
from tests.test_bot import Env, make_env

# У Санты нарочно «узнаваемые» данные: тест ищет их в исходящих запросах.
SANTA_DATA = {"id": 777001, "first_name": "Секретослав", "username": "secret_santa_77"}


@pytest.fixture
def env(session_factory: async_sessionmaker[AsyncSession]) -> Env:
    return make_env(session_factory)


async def setup_drawn_game(
    factory: async_sessionmaker[AsyncSession], title: str = "Новый год 🎄", extra: int = 3
) -> tuple[int, User, User]:
    """Игра с жеребьёвкой. Возвращает (game_id, santa, его подопечный)."""
    santa = tg_user(SANTA_DATA["id"], SANTA_DATA["first_name"], SANTA_DATA["username"])
    async with factory() as s:
        await repo.get_or_create_user(s, santa.id, santa.first_name, santa.username)
        game = await repo.create_game(s, santa.id, title)
        await repo.add_participant(s, game.id, santa.id)
        others = []
        for i in range(extra):
            uid = 500 + i + 10 * game.id
            await repo.get_or_create_user(s, uid, f"Участник{uid}", f"user{uid}")
            await repo.add_participant(s, game.id, uid)
            others.append(uid)
        await draw_game(s, game.id, santa.id)
        await s.commit()
        recipient_id = await s.scalar(
            select(Assignment.recipient_id).where(
                Assignment.game_id == game.id, Assignment.santa_id == santa.id
            )
        )
        user = await repo.get_user(s, recipient_id)
        return game.id, santa, tg_user(user.id, user.first_name, user.username)


async def press_chat(env: Env, user: User, target: ChatTarget, game_id: int = 0) -> None:
    data = ChatCallback(target=target, game_id=game_id).pack()
    await env.dp.feed_update(env.bot, callback_update(user, data))


async def stored_messages(env: Env) -> list[Message]:
    async with env.factory() as s:
        return list(await s.scalars(select(Message).order_by(Message.id)))


async def wait_rate_limit(env: Env) -> None:
    """Сдвигает время последних сообщений в прошлое, чтобы не ждать 3 секунды."""
    async with env.factory() as s:
        for m in await s.scalars(select(Message)):
            m.created_at = datetime.now(UTC) - timedelta(seconds=10)
        await s.commit()


# --- переписка в боте ---


async def test_santa_writes_recipient_replies(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)

    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    assert env.tg.last_text(santa.id) == texts.ask_message_to_recipient("Новый год 🎄")
    await env.send(santa, "Привет! Что хочешь в подарок?")

    incoming = env.tg.sent(recipient.id)[-1]
    assert incoming.text == f"{texts.FROM_SANTA}\n\nПривет! Что хочешь в подарок?"
    reply_btn = incoming.reply_markup.inline_keyboard[0][0]
    assert reply_btn.text == texts.BTN_REPLY
    assert ChatCallback.unpack(reply_btn.callback_data) == ChatCallback(
        target=ChatTarget.SANTA, game_id=game_id
    )
    assert env.tg.last_text(santa.id) == texts.MESSAGE_SENT

    await wait_rate_limit(env)
    await env.dp.feed_update(env.bot, callback_update(recipient, reply_btn.callback_data))
    await env.send(recipient, "Носки с оленями 🦌")
    assert env.tg.last_text(santa.id) == f"{texts.FROM_RECIPIENT}\n\nНоски с оленями 🦌"

    messages = await stored_messages(env)
    assert [(m.direction, m.from_user_id, m.to_user_id, m.text) for m in messages] == [
        (MessageDirection.SANTA_TO_RECIPIENT, santa.id, recipient.id, "Привет! Что хочешь в подарок?"),
        (MessageDirection.RECIPIENT_TO_SANTA, recipient.id, santa.id, "Носки с оленями 🦌"),
    ]


async def test_write_command_single_game_skips_choice(env: Env) -> None:
    _, santa, _ = await setup_drawn_game(env.factory)
    await env.send(santa, "/write")
    assert env.tg.last_text(santa.id) == texts.ask_message_to_recipient("Новый год 🎄")


async def test_write_command_asks_which_game(env: Env) -> None:
    g1, santa, _ = await setup_drawn_game(env.factory, "Офис")
    async with env.factory() as s:
        g2 = await repo.create_game(s, santa.id, "Семья")
        await repo.add_participant(s, g2.id, santa.id)
        for uid in (901, 902, 903):
            await repo.get_or_create_user(s, uid, f"U{uid}")
            await repo.add_participant(s, g2.id, uid)
        await draw_game(s, g2.id, santa.id)
        await s.commit()
        g2_id = g2.id

    await env.send(santa, "/reply")
    msg = env.tg.sent(santa.id)[-1]
    assert msg.text == texts.CHOOSE_GAME
    choices = [ChatCallback.unpack(b.callback_data) for row in msg.reply_markup.inline_keyboard for b in row]
    assert {c.game_id for c in choices} == {g1, g2_id}
    assert all(c.target is ChatTarget.SANTA for c in choices)

    await press_chat(env, santa, ChatTarget.SANTA, g2_id)
    assert env.tg.last_text(santa.id) == texts.ask_message_to_santa("Семья")


async def test_no_chat_before_draw(env: Env) -> None:
    owner = tg_user(1, "Оля")
    await env.send(owner, "/new")
    await env.send(owner, "Игра")
    await env.send(owner, "/write")
    assert env.tg.last_text(owner.id) == texts.NO_CHAT_GAMES


async def test_foreign_game_button_rejected(env: Env) -> None:
    game_id, _, _ = await setup_drawn_game(env.factory)
    stranger = tg_user(4242, "Чужой")
    await press_chat(env, stranger, ChatTarget.RECIPIENT, game_id)
    assert env.tg.last_text(stranger.id) == texts.CHAT_GAME_UNAVAILABLE


async def test_rate_limit(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    await env.send(santa, "Первое")
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    await env.send(santa, "Второе сразу же")
    assert env.tg.last_text(santa.id).startswith("Не так быстро")
    assert len(env.tg.sent(recipient.id)) == 1  # дошло только первое
    assert [m.text for m in await stored_messages(env)] == ["Первое"]


async def test_too_long(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    await env.send(santa, "я" * 1001)
    assert env.tg.last_text(santa.id) == texts.message_too_long(1000)
    assert env.tg.sent(recipient.id) == []
    await env.send(santa, "я" * 1000)  # всё ещё в режиме ввода
    assert env.tg.sent(recipient.id)[-1].text.endswith("я" * 1000)


async def test_photo_copied_not_forwarded(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    photo = [PhotoSize(file_id="f1", file_unique_id="u1", width=10, height=10)]
    await env.dp.feed_update(env.bot, content_update(santa, photo=photo, caption="Смотри, ёлка <3"))

    copy = env.tg.of_type(CopyMessage)[-1]
    assert copy.chat_id == recipient.id
    assert copy.caption == f"{texts.FROM_SANTA}\n\nСмотри, ёлка &lt;3"
    assert (await stored_messages(env))[-1].text == "Смотри, ёлка <3"


async def test_sticker_with_header(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    sticker = Sticker(
        file_id="s1",
        file_unique_id="su1",
        type="regular",
        width=512,
        height=512,
        is_animated=False,
        is_video=False,
    )
    await env.dp.feed_update(env.bot, content_update(santa, sticker=sticker))

    sent = env.tg.to_chat(recipient.id)
    assert isinstance(sent[0], SendMessage) and sent[0].text == texts.FROM_SANTA
    assert isinstance(sent[1], CopyMessage)
    assert (await stored_messages(env))[-1].text == texts.STICKER_FALLBACK


async def test_unsupported_content(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    await env.dp.feed_update(
        env.bot, content_update(santa, contact={"phone_number": "+7", "first_name": "X"})
    )
    assert env.tg.last_text(santa.id) == texts.UNSUPPORTED_CONTENT
    assert env.tg.to_chat(recipient.id) == []


async def test_blocked_recipient(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)
    env.tg.blocked.add(recipient.id)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    await env.send(santa, "Привет")
    assert env.tg.last_text(santa.id) == texts.MESSAGE_NOT_DELIVERED
    assert await stored_messages(env) == []


async def test_cancel(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    await env.send(santa, "/cancel")
    await env.send(santa, "это уже не сообщение")
    assert env.tg.to_chat(recipient.id) == []


async def test_deep_link_from_mini_app(env: Env) -> None:
    game_id, santa, _ = await setup_drawn_game(env.factory)
    await env.send(santa, f"/start write_{game_id}")
    assert env.tg.last_text(santa.id) == texts.ask_message_to_recipient("Новый год 🎄")


async def test_my_shows_chat_buttons(env: Env) -> None:
    game_id, santa, _ = await setup_drawn_game(env.factory)
    await env.send(santa, "/my")
    markup = env.tg.sent(santa.id)[-1].reply_markup
    targets = [ChatCallback.unpack(b.callback_data) for row in markup.inline_keyboard for b in row]
    assert targets == [
        ChatCallback(target=ChatTarget.RECIPIENT, game_id=game_id),
        ChatCallback(target=ChatTarget.SANTA, game_id=game_id),
    ]


# --- анонимность ---


def visible_content(request: object) -> str:
    """Всё, что адресат может увидеть: текст, подпись и кнопки (включая callback_data)."""
    parts = [getattr(request, "text", None) or "", getattr(request, "caption", None) or ""]
    markup = getattr(request, "reply_markup", None)
    if markup is not None:
        parts.append(json.dumps(markup.model_dump(mode="json"), ensure_ascii=False))
    return "\n".join(parts)


async def test_recipient_never_sees_santa_identity(env: Env) -> None:
    game_id, santa, recipient = await setup_drawn_game(env.factory)

    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    await env.send(santa, "Текстовое сообщение")
    await wait_rate_limit(env)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    photo = [PhotoSize(file_id="f1", file_unique_id="u1", width=10, height=10)]
    await env.dp.feed_update(env.bot, content_update(santa, photo=photo, caption="Фото"))
    await wait_rate_limit(env)
    await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
    sticker = Sticker(
        file_id="s1",
        file_unique_id="su1",
        type="regular",
        width=1,
        height=1,
        is_animated=False,
        is_video=False,
    )
    await env.dp.feed_update(env.bot, content_update(santa, sticker=sticker))

    outgoing = env.tg.to_chat(recipient.id)
    assert len(outgoing) == 4  # текст, фото, заголовок стикера, стикер
    for request in outgoing:
        content = visible_content(request)
        for secret in (str(SANTA_DATA["id"]), SANTA_DATA["first_name"], SANTA_DATA["username"]):
            assert secret not in content, f"{type(request).__name__} раскрывает «{secret}»"
    # Ничего не пересылается через forward_message — только новые сообщения и копии.
    assert {type(r) for r in outgoing} <= {SendMessage, CopyMessage}


# --- сервис ---


async def test_rate_limit_window(session: AsyncSession) -> None:
    game_id, santa, recipient = await setup_drawn_game(_factory_of(session))
    t0 = datetime(2026, 12, 24, 12, 0, 0, tzinfo=UTC)
    await chat.record_message(
        session, game_id, santa.id, recipient.id, MessageDirection.SANTA_TO_RECIPIENT, "a", now=t0
    )
    with pytest.raises(chat.RateLimited):
        await chat.check_can_send(session, santa.id, "b", now=t0 + timedelta(seconds=2.9))
    await chat.check_can_send(session, santa.id, "b", now=t0 + timedelta(seconds=3))
    # лимит у каждого свой
    await chat.check_can_send(session, recipient.id, "c", now=t0 + timedelta(seconds=1))


async def test_resolve_peer_only_own_pair(session: AsyncSession) -> None:
    game_id, santa, recipient = await setup_drawn_game(_factory_of(session))
    assert (
        await chat.resolve_peer(session, game_id, santa.id, MessageDirection.SANTA_TO_RECIPIENT)
        == recipient.id
    )
    assert (
        await chat.resolve_peer(session, game_id, recipient.id, MessageDirection.RECIPIENT_TO_SANTA)
        == santa.id
    )
    with pytest.raises(chat.ChatGameNotFound):
        await chat.resolve_peer(session, game_id, 4242, MessageDirection.SANTA_TO_RECIPIENT)


def _factory_of(session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(session.bind, expire_on_commit=False)
