from aiogram import Bot, F, Router
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards, texts
from app.bot.utils import get_bot_username
from app.config import Settings
from app.db.models import User
from app.services.games import TITLE_MAX_LENGTH, InvalidTitle, create_game_with_owner



class NewGame(StatesGroup):
    title = State()


async def cmd_new(message: Message, state: FSMContext) -> None:
    await state.set_state(NewGame.title)
    await message.answer(texts.ASK_TITLE)


async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if await state.get_state() is None:
        await message.answer(texts.NOTHING_TO_CANCEL)
        return
    await state.clear()
    await message.answer(texts.CANCELLED)


async def title_is_command(message: Message) -> None:
    await message.answer(texts.TITLE_NOT_COMMAND)


async def got_title(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    db_user: User,
    bot: Bot,
    settings: Settings,
) -> None:
    try:
        game = await create_game_with_owner(session, db_user.id, message.text)
    except InvalidTitle:
        await message.answer(texts.TITLE_INVALID.format(max=TITLE_MAX_LENGTH))
        return
    await session.commit()
    await state.clear()
    username = await get_bot_username(bot, settings)
    link = f"https://t.me/{username}?start=join_{game.invite_code}"
    await message.answer(
        texts.game_created(game.title, link), reply_markup=keyboards.manage_game(game.id)
    )


async def title_not_text(message: Message) -> None:
    await message.answer(texts.TITLE_NOT_TEXT)


def build_router() -> Router:
    router = Router(name="new_game")
    router.message.register(cmd_new, Command("new"))
    router.message.register(cmd_cancel, Command("cancel"))
    router.message.register(title_is_command, StateFilter(NewGame.title), F.text.startswith("/"))
    router.message.register(got_title, StateFilter(NewGame.title), F.text)
    router.message.register(title_not_text, StateFilter(NewGame.title))
    return router
