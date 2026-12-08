"""Сквозной сценарий финальной ревизии: игра от создания до анонимной переписки.

Бот — через Dispatcher.feed_update (FakeTelegram), Mini App — через API с debug-авторизацией,
всё на одной БД. По ходу собираются все ответы API и все исходящие запросы бота,
а в конце проверяется, что никто не может узнать своего Санту.
"""

import json
import re
from typing import Any

from aiogram.methods import CopyMessage, ForwardMessage, ForwardMessages, SendMessage, TelegramMethod
from aiogram.types import InlineKeyboardMarkup, User
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import texts
from app.bot.callbacks import ChatTarget, GameAction
from app.db.models import Assignment, Game, GameStatus, Message
from tests.fakes import callback_update, tg_user
from tests.test_api import make_client, make_settings
from tests.test_bot import Env, make_env
from tests.test_chat import press_chat, wait_rate_limit

# Уникальные «узнаваемые» ID, имена и username: их легко искать в ответах подстрокой.
PLAYERS = [
    tg_user(7100001, "Аглая", "aglaya_org"),
    tg_user(7100002, "Борислав", "borislav_b"),
    tg_user(7100003, "Василиса", "vasilisa_v"),
    tg_user(7100004, "Гордей", "gordey_g"),
    tg_user(7100005, "Доминика", "dominika_d"),
]
ORGANIZER = PLAYERS[0]
BY_ID = {p.id: p for p in PLAYERS}


def identity(user: User) -> list[str]:
    """Всё, по чему можно узнать человека."""
    assert user.username is not None
    return [str(user.id), user.first_name, user.username]


def dump(request: TelegramMethod[Any]) -> str:
    # default=str: у неуказанных полей aiogram ставит маркер Default, его JSON не знает
    return json.dumps(request.model_dump(exclude_none=True), default=str, ensure_ascii=False)


def markup_of(request: TelegramMethod[Any]) -> InlineKeyboardMarkup:
    markup = getattr(request, "reply_markup", None)
    assert isinstance(markup, InlineKeyboardMarkup)
    return markup


async def pairs(factory: async_sessionmaker[AsyncSession], game_id: int) -> dict[int, int]:
    async with factory() as s:
        rows = await s.execute(
            select(Assignment.santa_id, Assignment.recipient_id).where(Assignment.game_id == game_id)
        )
        return {santa: recipient for santa, recipient in rows.all()}


def debug(user: User) -> dict[str, str]:
    return {"Authorization": f"debug {user.id}"}


async def create_and_join(env: Env) -> int:
    """Организатор создаёт игру через /new, все пятеро вступают по ссылке."""
    await env.send(ORGANIZER, "/new")
    await env.send(ORGANIZER, "Офисный Санта")
    match = re.search(r"start=join_([A-Za-z0-9_-]+)", env.tg.last_text(ORGANIZER.id))
    assert match is not None
    code = match.group(1)
    for player in PLAYERS:
        await env.send(player, f"/start join_{code}")
    game_id = await env.scalar(select(Game.id).where(Game.invite_code == code))
    assert isinstance(game_id, int)
    return game_id


def assert_spin_buttons(env: Env, game_id: int) -> None:
    """Каждому пришла кнопка «Крутить колесо» на Mini App с его игрой."""
    for player in PLAYERS:
        spin_buttons = [
            b
            for r in env.tg.sent(player.id)
            if r.reply_markup is not None
            for row in markup_of(r).inline_keyboard
            for b in row
            if b.web_app is not None
        ]
        assert spin_buttons and spin_buttons[0].text == texts.BTN_SPIN
        assert spin_buttons[0].web_app is not None
        assert spin_buttons[0].web_app.url.endswith(f"game={game_id}")


async def spin_everyone(
    factory: async_sessionmaker[AsyncSession], game_id: int, recipient_of: dict[int, int]
) -> dict[int, list[Any]]:
    """Каждый открывает Mini App и крутит колесо (API, debug-авторизация). Возвращает все ответы."""
    responses: dict[int, list[Any]] = {p.id: [] for p in PLAYERS}
    async with await make_client(factory, make_settings(debug=True)) as client:
        for player in PLAYERS:
            log = responses[player.id]
            got = await client.get(f"/api/games/{game_id}", headers=debug(player))
            assert got.status_code == 200 and got.json()["spun"] is False
            log.append(got.json())

            wheel = await client.get(f"/api/games/{game_id}/wheel", headers=debug(player))
            assert wheel.status_code == 200
            log.append(wheel.json())
            names = wheel.json()["names"]
            assert sorted(names) == sorted(p.first_name for p in PLAYERS if p.id != player.id)

            spin = await client.post(f"/api/games/{game_id}/spin", headers=debug(player))
            assert spin.status_code == 200
            log.append(spin.json())
            recipient = BY_ID[recipient_of[player.id]]
            assert spin.json()["recipient_name"] == recipient.first_name
            assert names[spin.json()["target_index"]] == recipient.first_name

            again = await client.post(f"/api/games/{game_id}/spin", headers=debug(player))
            assert again.json() == spin.json()  # повторное вращение ничего не меняет
            card = await client.get(f"/api/games/{game_id}/recipient", headers=debug(player))
            assert card.status_code == 200
            log.append(card.json())
    return responses


async def chat_round(env: Env, game_id: int, recipient_of: dict[int, int]) -> None:
    """Каждый Санта пишет подопечному, каждый подопечный отвечает кнопкой «Ответить»."""
    santa_of = {r: s for s, r in recipient_of.items()}
    for santa in PLAYERS:
        await press_chat(env, santa, ChatTarget.RECIPIENT, game_id)
        await env.send(santa, "Привет! Что тебе подарить?")
        delivered = env.tg.to_chat(recipient_of[santa.id])[-1]
        assert isinstance(delivered, SendMessage)
        assert delivered.text.startswith(texts.FROM_SANTA)
        assert env.tg.last_text(santa.id) == texts.MESSAGE_SENT

    await wait_rate_limit(env)
    for recipient in PLAYERS:
        incoming = [
            r
            for r in env.tg.sent(recipient.id)
            if r.text.startswith(texts.FROM_SANTA) and r.reply_markup is not None
        ][-1]
        button = markup_of(incoming).inline_keyboard[0][0]
        assert button.callback_data is not None
        await env.dp.feed_update(env.bot, callback_update(recipient, button.callback_data))
        await env.send(recipient, "Спасибо! Люблю книги 📚")
        delivered = env.tg.to_chat(santa_of[recipient.id])[-1]
        assert isinstance(delivered, SendMessage)
        assert delivered.text.startswith(texts.FROM_RECIPIENT)


def assert_api_hides_santa(responses: list[Any], recipient: User) -> None:
    """Никаких ID и username вообще; чужие имена — только в общем списке колеса."""
    for response in responses:
        text = json.dumps(response, ensure_ascii=False)
        assert "santa" not in text.lower()
        for other in PLAYERS:
            assert str(other.id) not in text
            assert other.username is not None and other.username not in text
            if "names" not in response and other.id != recipient.id:
                assert other.first_name not in text, response


def assert_bot_hides_santa(env: Env, player: User, santa: User) -> None:
    """После жеребьёвки ни одно сообщение, подпись или кнопка игроку не называет его Санту."""
    for request in env.tg.to_chat(player.id):
        payload = dump(request)
        for marker in identity(santa):
            assert marker not in payload, (player.first_name, marker, payload)


def assert_no_forwards_or_ids_in_buttons(env: Env) -> None:
    assert not env.tg.of_type(ForwardMessage) and not env.tg.of_type(ForwardMessages)
    buttons = [
        button
        for request in env.tg.requests
        if isinstance(request, SendMessage | CopyMessage) and request.reply_markup is not None
        for row in markup_of(request).inline_keyboard
        for button in row
    ]
    for button in buttons:
        for other in PLAYERS:
            assert str(other.id) not in (button.callback_data or "")
            assert str(other.id) not in (button.url or "")


async def test_full_game_without_santa_leaks(session_factory: async_sessionmaker[AsyncSession]) -> None:
    env: Env = make_env(session_factory)
    game_id = await create_and_join(env)

    # Организатор закрывает регистрацию: жеребьёвка и рассылка.
    env.tg.clear()  # дальше проверяем всё, что уходит после жеребьёвки
    await env.press(ORGANIZER, GameAction.CLOSE, game_id)
    await env.press(ORGANIZER, GameAction.CLOSE_CONFIRM, game_id)
    assert (await env.game(game_id)).status is GameStatus.DRAWN

    recipient_of = await pairs(session_factory, game_id)
    santa_of = {r: s for s, r in recipient_of.items()}
    assert sorted(recipient_of) == sorted(BY_ID) == sorted(santa_of)
    assert all(s != r for s, r in recipient_of.items())
    assert_spin_buttons(env, game_id)

    api_responses = await spin_everyone(session_factory, game_id, recipient_of)
    await chat_round(env, game_id, recipient_of)
    async with session_factory() as s:
        stored = list(await s.scalars(select(Message).where(Message.game_id == game_id)))
    assert len(stored) == 2 * len(PLAYERS)

    # Утечки: никто не узнаёт своего Санту.
    for player in PLAYERS:
        assert_api_hides_santa(api_responses[player.id], BY_ID[recipient_of[player.id]])
        assert_bot_hides_santa(env, player, BY_ID[santa_of[player.id]])
    assert_no_forwards_or_ids_in_buttons(env)
