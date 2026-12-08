"""Сценарии бота без реального Telegram: апдейты идут через диспетчер,
запросы к API перехватывает FakeTelegram, данные — в in-memory SQLite."""

import re
from dataclasses import dataclass

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.methods import EditMessageText, SendMessage
from aiogram.types import Chat, InlineKeyboardMarkup, User
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import texts
from app.bot.callbacks import GameAction, GameCallback
from app.bot.setup import create_dispatcher
from app.config import Settings
from app.db.models import Assignment, Game, GameStatus, Participant
from app.services.draw import MIN_PARTICIPANTS
from tests.fakes import FakeTelegram, alerts, callback_update, message_update, tg_user

OWNER = tg_user(1, "Оля", "olya")
BOB = tg_user(2, "Боря")
VIKA = tg_user(3, "Вика", "vika")
DIMA = tg_user(4, "Дима")
EVA = tg_user(5, "Ева")


@dataclass
class Env:
    dp: Dispatcher
    bot: Bot
    tg: FakeTelegram
    factory: async_sessionmaker[AsyncSession]

    async def send(self, user: User, text: str) -> None:
        await self.dp.feed_update(self.bot, message_update(user, text))

    async def press(self, user: User, action: GameAction, game_id: int) -> None:
        data = GameCallback(action=action, game_id=game_id).pack()
        await self.dp.feed_update(self.bot, callback_update(user, data))

    async def scalar(self, stmt):
        async with self.factory() as s:
            return await s.scalar(stmt)

    async def game(self, game_id: int) -> Game:
        async with self.factory() as s:
            return await s.get(Game, game_id)

    async def create_game(self, title: str = "Новый год 🎄") -> tuple[int, str]:
        """Создаёт игру через /new от имени OWNER. Возвращает (game_id, invite_code)."""
        await self.send(OWNER, "/new")
        await self.send(OWNER, title)
        code = re.search(r"start=join_([A-Za-z0-9_-]+)", self.tg.last_text(OWNER.id)).group(1)
        game_id = await self.scalar(select(Game.id).where(Game.invite_code == code))
        return game_id, code


def make_env(factory: async_sessionmaker[AsyncSession], **settings: object) -> Env:
    tg = FakeTelegram()
    bot = Bot(token="42:TEST", session=tg, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    cfg = Settings(
        _env_file=None,
        bot_token="",
        bot_username="",
        webapp_url=settings.pop("webapp_url", "https://santa.example"),
        broadcast_delay=0,
    )
    return Env(create_dispatcher(factory, cfg), bot, tg, factory)


@pytest.fixture
def env(session_factory: async_sessionmaker[AsyncSession]) -> Env:
    return make_env(session_factory)


def buttons(markup: InlineKeyboardMarkup | None) -> list[str]:
    assert markup is not None
    return [b.text for row in markup.inline_keyboard for b in row]


# --- /start ---


async def test_start_replies_hello(env: Env) -> None:
    await env.send(OWNER, "/start")
    assert env.tg.last_text(OWNER.id).startswith("Привет! 🎅")


async def test_start_with_unknown_payload_is_plain_start(env: Env) -> None:
    await env.send(OWNER, "/start promo")
    assert env.tg.last_text(OWNER.id) == texts.START


# --- /new ---


async def test_new_game_flow(env: Env) -> None:
    await env.send(OWNER, "/new")
    assert env.tg.last_text(OWNER.id) == texts.ASK_TITLE

    await env.send(OWNER, "  Новый   год 🎄 ")
    reply = env.tg.sent(OWNER.id)[-1]
    game = await env.scalar(select(Game))
    assert game.title == "Новый год 🎄"
    assert game.owner_id == OWNER.id
    assert f"https://t.me/santa_test_bot?start=join_{game.invite_code}" in reply.text
    assert buttons(reply.reply_markup) == [texts.BTN_PARTICIPANTS, texts.BTN_CLOSE]
    # Организатор сразу участник.
    assert await env.scalar(select(Participant.user_id).where(Participant.game_id == game.id)) == OWNER.id


async def test_new_game_uses_bot_username_from_settings(session_factory) -> None:
    env = make_env(session_factory)
    env.dp["settings"].bot_username = "@my_santa_bot"
    _, code = await env.create_game()
    assert f"https://t.me/my_santa_bot?start=join_{code}" in env.tg.last_text(OWNER.id)


async def test_new_game_invalid_title_then_valid(env: Env) -> None:
    await env.send(OWNER, "/new")
    await env.send(OWNER, "я" * 65)
    assert env.tg.last_text(OWNER.id) == texts.TITLE_INVALID.format(max=64)
    assert await env.scalar(select(func.count()).select_from(Game)) == 0

    await env.send(OWNER, "Ёлка")
    assert await env.scalar(select(Game.title)) == "Ёлка"


async def test_new_game_command_instead_of_title(env: Env) -> None:
    await env.send(OWNER, "/new")
    await env.send(OWNER, "/whatever")
    assert env.tg.last_text(OWNER.id) == texts.TITLE_NOT_COMMAND


async def test_new_game_cancel(env: Env) -> None:
    await env.send(OWNER, "/new")
    await env.send(OWNER, "/cancel")
    assert env.tg.last_text(OWNER.id) == texts.CANCELLED
    env.tg.clear()
    await env.send(OWNER, "просто текст")
    assert env.tg.sent() == []
    assert await env.scalar(select(func.count()).select_from(Game)) == 0


async def test_title_is_html_escaped(env: Env) -> None:
    await env.create_game("<b>Офис</b> & Co")
    assert "«&lt;b&gt;Офис&lt;/b&gt; &amp; Co»" in env.tg.last_text(OWNER.id)


# --- вступление ---


async def test_join_game(env: Env) -> None:
    game_id, code = await env.create_game()
    env.tg.clear()

    await env.send(BOB, f"/start join_{code}")
    assert env.tg.last_text(BOB.id) == "Ты в игре „Новый год 🎄“! Жди жеребьёвку 🎄"
    assert env.tg.last_text(OWNER.id) == texts.owner_new_participant("Боря", "Новый год 🎄", 2)
    count = await env.scalar(
        select(func.count()).select_from(Participant).where(Participant.game_id == game_id)
    )
    assert count == 2


async def test_join_twice(env: Env) -> None:
    _, code = await env.create_game()
    await env.send(BOB, f"/start join_{code}")
    env.tg.clear()

    await env.send(BOB, f"/start join_{code}")
    assert env.tg.last_text(BOB.id) == texts.already_joined("Новый год 🎄")
    assert env.tg.sent(OWNER.id) == []  # организатора повторно не беспокоим


async def test_owner_opens_own_link(env: Env) -> None:
    _, code = await env.create_game()
    env.tg.clear()
    await env.send(OWNER, f"/start join_{code}")
    assert [m.text for m in env.tg.sent()] == [texts.already_joined("Новый год 🎄")]


async def test_join_unknown_game(env: Env) -> None:
    await env.send(BOB, "/start join_nope1234")
    assert env.tg.last_text(BOB.id) == texts.GAME_NOT_FOUND


async def test_join_when_owner_blocked_bot(env: Env) -> None:
    _, code = await env.create_game()
    env.tg.blocked.add(OWNER.id)
    await env.send(BOB, f"/start join_{code}")
    assert env.tg.last_text(BOB.id) == texts.joined("Новый год 🎄")


# --- /my ---


async def test_my_without_games(env: Env) -> None:
    await env.send(BOB, "/my")
    assert env.tg.last_text(BOB.id) == texts.NO_GAMES


async def test_my_lists_games(env: Env) -> None:
    _, code = await env.create_game("Офис")
    await env.send(BOB, f"/start join_{code}")
    await env.send(BOB, "/new")
    await env.send(BOB, "Семья")

    await env.send(BOB, "/my")
    reply = env.tg.sent(BOB.id)[-1]
    assert "„Семья“ — 📝 идёт регистрация, участников: 1 · 👑 ты организатор" in reply.text
    assert "„Офис“ — 📝 идёт регистрация, участников: 2" in reply.text
    assert "„Офис“ — 📝 идёт регистрация, участников: 2 · 👑" not in reply.text
    # Кнопки управления — только для своей игры.
    assert buttons(reply.reply_markup) == ["👥 Семья", "🔒 Закрыть"]


# --- участники ---


async def test_participants_for_owner(env: Env) -> None:
    game_id, code = await env.create_game()
    await env.send(BOB, f"/start join_{code}")
    await env.send(VIKA, f"/start join_{code}")
    env.tg.clear()

    await env.press(OWNER, GameAction.PARTICIPANTS, game_id)
    text = env.tg.last_text(OWNER.id)
    assert "(3)" in text
    assert "1. Оля (@olya)\n2. Боря\n3. Вика (@vika)" in text


async def test_participants_hidden_from_others(env: Env) -> None:
    game_id, code = await env.create_game()
    await env.send(BOB, f"/start join_{code}")
    env.tg.clear()

    await env.press(BOB, GameAction.PARTICIPANTS, game_id)
    assert alerts(env.tg) == [texts.ONLY_OWNER]
    assert env.tg.sent() == []


# --- закрытие регистрации ---


async def join_all(env: Env, code: str, *users: User) -> None:
    for user in users:
        await env.send(user, f"/start join_{code}")


async def test_close_needs_four_participants(env: Env) -> None:
    """При трёх участниках каждый вычислил бы своего Санту, поэтому нужно минимум 4."""
    game_id, code = await env.create_game()
    await join_all(env, code, BOB, VIKA)
    env.tg.clear()

    await env.press(OWNER, GameAction.CLOSE, game_id)
    assert alerts(env.tg) == [texts.not_enough_participants(3, MIN_PARTICIPANTS)]
    assert env.tg.sent() == []


async def test_close_confirm_and_broadcast(env: Env) -> None:
    game_id, code = await env.create_game()
    await join_all(env, code, BOB, VIKA, DIMA)
    env.tg.blocked.add(DIMA.id)
    env.tg.clear()

    await env.press(OWNER, GameAction.CLOSE, game_id)
    confirm = env.tg.sent(OWNER.id)[-1]
    assert confirm.text.startswith("Точно закрыть регистрацию")
    assert buttons(confirm.reply_markup) == [texts.BTN_CONFIRM_CLOSE, texts.BTN_CANCEL_CLOSE]
    assert (await env.game(game_id)).status is GameStatus.REGISTRATION
    env.tg.clear()

    await env.press(OWNER, GameAction.CLOSE_CONFIRM, game_id)

    game = await env.game(game_id)
    assert game.status is GameStatus.DRAWN
    assert await env.scalar(select(func.count()).select_from(Assignment)) == 4
    assert env.tg.of_type(EditMessageText)[0].text == texts.drawn_broadcasting("Новый год 🎄", 4)

    for user in (OWNER, BOB, VIKA):
        msg = next(m for m in env.tg.sent(user.id) if m.text == texts.draw_ready("Новый год 🎄"))
        button = msg.reply_markup.inline_keyboard[0][0]
        assert button.text == texts.BTN_SPIN
        assert buttons(msg.reply_markup)[1:] == [texts.BTN_WRITE_RECIPIENT, texts.BTN_WRITE_SANTA]
        assert button.web_app.url == f"https://santa.example?game={game_id}"
    assert env.tg.sent(DIMA.id) == []  # заблокировал бота — рассылка не падает

    report = env.tg.last_text(OWNER.id)
    assert report.startswith("✅ Готово! Сообщение получили 3 из 4 участников.")
    assert "Дима" in report


async def test_double_confirm_does_not_redraw(env: Env) -> None:
    game_id, code = await env.create_game()
    await join_all(env, code, BOB, VIKA, DIMA)
    await env.press(OWNER, GameAction.CLOSE_CONFIRM, game_id)
    env.tg.clear()

    await env.press(OWNER, GameAction.CLOSE_CONFIRM, game_id)
    assert alerts(env.tg) == [texts.ALREADY_DRAWN]
    assert env.tg.sent() == []
    assert await env.scalar(select(func.count()).select_from(Assignment)) == 4


async def test_close_by_not_owner(env: Env) -> None:
    game_id, code = await env.create_game()
    await join_all(env, code, BOB, VIKA)
    env.tg.clear()

    await env.press(BOB, GameAction.CLOSE, game_id)
    await env.press(BOB, GameAction.CLOSE_CONFIRM, game_id)  # подделанный callback
    assert alerts(env.tg) == [texts.ONLY_OWNER, texts.ONLY_OWNER]
    assert (await env.game(game_id)).status is GameStatus.REGISTRATION


async def test_close_cancel(env: Env) -> None:
    game_id, code = await env.create_game()
    await join_all(env, code, BOB, VIKA)
    await env.press(OWNER, GameAction.CLOSE, game_id)
    env.tg.clear()

    await env.press(OWNER, GameAction.CLOSE_CANCEL, game_id)
    assert env.tg.of_type(EditMessageText)[0].text == texts.CLOSE_CANCELLED
    assert (await env.game(game_id)).status is GameStatus.REGISTRATION


async def test_join_after_close(env: Env) -> None:
    game_id, code = await env.create_game()
    await join_all(env, code, BOB, VIKA, DIMA)
    await env.press(OWNER, GameAction.CLOSE_CONFIRM, game_id)

    await env.send(EVA, f"/start join_{code}")
    assert env.tg.last_text(EVA.id) == texts.registration_closed("Новый год 🎄")


async def test_broadcast_without_https_webapp(session_factory) -> None:
    env = make_env(session_factory, webapp_url="http://localhost:5173")
    game_id, code = await env.create_game()
    await join_all(env, code, BOB, VIKA, DIMA)
    env.tg.clear()

    await env.press(OWNER, GameAction.CLOSE_CONFIRM, game_id)
    msg = env.tg.sent(BOB.id)[0]
    assert msg.text == texts.draw_ready("Новый год 🎄") + texts.DRAW_READY_NO_WEBAPP
    # Без HTTPS кнопки колеса нет, но кнопки переписки остаются.
    assert buttons(msg.reply_markup) == [texts.BTN_WRITE_RECIPIENT, texts.BTN_WRITE_SANTA]


async def test_group_chats_ignored(env: Env) -> None:
    update = message_update(OWNER, "/start")
    message = update.message.model_copy(update={"chat": Chat(id=-100, type="group")})
    await env.dp.feed_update(env.bot, update.model_copy(update={"message": message}))
    assert env.tg.of_type(SendMessage) == []
