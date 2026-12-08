"""Анонимная переписка: кнопки, выбор игры, ввод сообщения и доставка.

Анонимность: адресату уходит новое сообщение от имени бота (send_message) или копия
(copy_message — без «Переслано от»). Имя, username и ID отправителя не передаются никогда.
"""

import logging

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards, texts
from app.bot.callbacks import ChatCallback, ChatTarget
from app.db.models import MessageDirection, User
from app.services import chat

logger = logging.getLogger(__name__)

CAPTION_LIMIT = 1024  # лимит подписи к фото в Telegram

DIRECTIONS = {
    ChatTarget.RECIPIENT: MessageDirection.SANTA_TO_RECIPIENT,
    ChatTarget.SANTA: MessageDirection.RECIPIENT_TO_SANTA,
}
# Кому «Ответить» у получателя: подопечный отвечает Санте и наоборот.
REPLY_TARGET = {
    MessageDirection.SANTA_TO_RECIPIENT: ChatTarget.SANTA,
    MessageDirection.RECIPIENT_TO_SANTA: ChatTarget.RECIPIENT,
}
HEADERS = {
    MessageDirection.SANTA_TO_RECIPIENT: texts.FROM_SANTA,
    MessageDirection.RECIPIENT_TO_SANTA: texts.FROM_RECIPIENT,
}


class ChatState(StatesGroup):
    waiting_message = State()


async def begin_chat(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    user_id: int,
    target: ChatTarget,
    game_id: int = 0,
) -> None:
    """Точка входа: выбрать игру (если нужно) и попросить текст."""
    games = await chat.list_chat_games(session, user_id)
    if game_id == 0:
        if not games:
            await message.answer(texts.NO_CHAT_GAMES)
            return
        if len(games) > 1:
            await message.answer(
                texts.CHOOSE_GAME,
                reply_markup=keyboards.choose_chat_game(target, [(g.id, g.title) for g in games]),
            )
            return
        game_id = games[0].id
    game = next((g for g in games if g.id == game_id), None)
    if game is None:
        await message.answer(texts.CHAT_GAME_UNAVAILABLE)
        return
    await state.set_state(ChatState.waiting_message)
    await state.update_data(game_id=game.id, target=target.value)
    prompt = (
        texts.ask_message_to_recipient(game.title)
        if target is ChatTarget.RECIPIENT
        else texts.ask_message_to_santa(game.title)
    )
    await message.answer(prompt)


async def cmd_write(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    await begin_chat(message, state, session, db_user.id, ChatTarget.RECIPIENT)


async def cmd_reply(message: Message, state: FSMContext, session: AsyncSession, db_user: User) -> None:
    await begin_chat(message, state, session, db_user.id, ChatTarget.SANTA)


async def chat_button(
    callback: CallbackQuery,
    callback_data: ChatCallback,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
) -> None:
    await callback.answer()
    if isinstance(callback.message, Message):
        await begin_chat(
            callback.message, state, session, db_user.id, callback_data.target, callback_data.game_id
        )


async def _deliver(
    bot: Bot, peer_id: int, message: Message, header: str, markup: InlineKeyboardMarkup
) -> bool:
    try:
        if message.text is not None:
            await bot.send_message(peer_id, texts.incoming(header, message.text), reply_markup=markup)
        elif message.photo:
            await bot.copy_message(
                chat_id=peer_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
                caption=texts.incoming(header, message.caption or ""),
                reply_markup=markup,
            )
        elif message.sticker:
            await bot.send_message(peer_id, header, reply_markup=markup)
            await bot.copy_message(
                chat_id=peer_id, from_chat_id=message.chat.id, message_id=message.message_id
            )
        else:
            return False
    except TelegramAPIError as e:
        logger.info("Анонимное сообщение не доставлено: %s", e)
        return False
    return True


async def got_message(
    message: Message, state: FSMContext, session: AsyncSession, db_user: User, bot: Bot
) -> None:
    data = await state.get_data()
    game_id = int(data["game_id"])
    direction = DIRECTIONS[ChatTarget(data["target"])]
    header = HEADERS[direction]

    body = message.text if message.text is not None else (message.caption or "")
    limit = chat.MAX_MESSAGE_LENGTH
    if message.photo:
        limit = min(limit, CAPTION_LIMIT - len(header) - 2)

    try:
        await chat.get_chat_game(session, game_id, db_user.id)
        peer_id = await chat.resolve_peer(session, game_id, db_user.id, direction)
        await chat.check_can_send(session, db_user.id, body, max_length=limit)
    except chat.TooLong:
        await message.answer(texts.message_too_long(limit))
        return
    except chat.RateLimited as e:
        await message.answer(texts.rate_limited(e.retry_after))
        return
    except chat.ChatGameNotFound:
        await state.clear()
        await message.answer(texts.CHAT_GAME_UNAVAILABLE)
        return

    markup = keyboards.chat_reply(REPLY_TARGET[direction], game_id)
    if not await _deliver(bot, peer_id, message, header, markup):
        await state.clear()
        await message.answer(texts.MESSAGE_NOT_DELIVERED)
        return

    stored = body or (texts.PHOTO_FALLBACK if message.photo else texts.STICKER_FALLBACK)
    await chat.record_message(session, game_id, db_user.id, peer_id, direction, stored)
    await session.commit()
    await state.clear()
    await message.answer(texts.MESSAGE_SENT)


async def chat_command_hint(message: Message) -> None:
    await message.answer(texts.CHAT_COMMAND_HINT)


async def unsupported(message: Message) -> None:
    await message.answer(texts.UNSUPPORTED_CONTENT)


def build_router() -> Router:
    """Команды и кнопки переписки (подключать до роутеров с FSM-вводом)."""
    router = Router(name="chat")
    router.message.register(cmd_write, Command("write"))
    router.message.register(cmd_reply, Command("reply"))
    router.callback_query.register(chat_button, ChatCallback.filter())
    return router


def build_input_router() -> Router:
    """Ввод сообщения в состоянии ожидания (подключать последним, после /cancel)."""
    router = Router(name="chat_input")
    waiting = StateFilter(ChatState.waiting_message)
    router.message.register(chat_command_hint, waiting, F.text.startswith("/"))
    router.message.register(got_message, waiting, F.text | F.photo | F.sticker)
    router.message.register(unsupported, waiting)
    return router
