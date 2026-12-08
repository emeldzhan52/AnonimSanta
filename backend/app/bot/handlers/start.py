import logging
import re

from aiogram import Bot, Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import texts
from app.bot.broadcast import send_safe
from app.bot.callbacks import ChatTarget
from app.bot.handlers.chat import begin_chat
from app.db.models import User
from app.services.games import JoinStatus, join_game

logger = logging.getLogger(__name__)

JOIN_RE = re.compile(r"^join_([A-Za-z0-9_-]+)$")
WRITE_RE = re.compile(r"^write_(\d+)$")  # из Mini App: «Написать подопечному»


async def start_deep_link(
    message: Message,
    command: CommandObject,
    session: AsyncSession,
    db_user: User,
    bot: Bot,
    state: FSMContext,
) -> None:
    write = WRITE_RE.match(command.args or "")
    if write is not None:
        await begin_chat(message, state, session, db_user.id, ChatTarget.RECIPIENT, int(write.group(1)))
        return
    match = JOIN_RE.match(command.args or "")
    if match is None:
        await message.answer(texts.START)
        return

    result = await join_game(session, match.group(1), db_user.id)
    game = result.game
    if game is None:  # JoinStatus.NOT_FOUND
        await message.answer(texts.GAME_NOT_FOUND)
        return
    match result.status:
        case JoinStatus.CLOSED:
            await message.answer(texts.registration_closed(game.title))
        case JoinStatus.ALREADY_JOINED:
            await message.answer(texts.already_joined(game.title))
        case JoinStatus.JOINED:
            await session.commit()  # фиксируем до уведомлений
            await message.answer(texts.joined(game.title))
            if game.owner_id != db_user.id:
                await send_safe(
                    bot,
                    game.owner_id,
                    texts.owner_new_participant(db_user.first_name, game.title, result.participants_count),
                )


async def cmd_start(message: Message) -> None:
    await message.answer(texts.START)


def build_router() -> Router:
    router = Router(name="start")
    router.message.register(start_deep_link, CommandStart(deep_link=True))
    router.message.register(cmd_start, CommandStart())
    return router
