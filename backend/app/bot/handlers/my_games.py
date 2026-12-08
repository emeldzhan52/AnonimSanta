from aiogram import Router
from aiogram.filters import Command
from aiogram.types import Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards, texts
from app.db.models import GameStatus, User
from app.services.games import list_user_games



async def cmd_my(message: Message, session: AsyncSession, db_user: User) -> None:
    games = await list_user_games(session, db_user.id)
    if not games:
        await message.answer(texts.NO_GAMES)
        return
    lines = [
        texts.my_game_line(g.game.title, g.game.status, g.participants_count, g.is_owner)
        for g in games
    ]
    manageable = [g.game for g in games if g.is_owner and g.game.status is GameStatus.REGISTRATION]
    chat_games = [g.game for g in games if g.game.status is not GameStatus.REGISTRATION]
    text = texts.MY_GAMES_HEADER + "\n".join(lines)
    if manageable:
        text += "\n" + texts.MY_GAMES_MANAGE_HINT
    if chat_games:
        text += "\n" + texts.MY_GAMES_CHAT_HINT
    await message.answer(text, reply_markup=keyboards.my_games(manageable, chat_games))


def build_router() -> Router:
    router = Router(name="my_games")
    router.message.register(cmd_my, Command("my"))
    return router
