"""Сборка бота и диспетчера."""

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.errors import on_error
from app.bot.handlers import build_router
from app.bot.middlewares import DbSessionMiddleware
from app.config import Settings

COMMANDS = [
    BotCommand(command="new", description="🎄 Создать игру"),
    BotCommand(command="my", description="📋 Мои игры"),
    BotCommand(command="write", description="✉️ Написать подопечному"),
    BotCommand(command="reply", description="✉️ Ответить Санте"),
    BotCommand(command="start", description="🎅 Начать"),
]


def create_dispatcher(
    session_factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    storage: BaseStorage | None = None,
) -> Dispatcher:
    dp = Dispatcher(storage=storage or MemoryStorage(), settings=settings)
    dp.update.middleware(DbSessionMiddleware(session_factory))
    # Бот работает только в личке.
    dp.message.filter(F.chat.type == "private")
    dp.include_router(build_router())
    dp.errors.register(on_error)
    return dp


def create_bot(token: str) -> Bot:
    return Bot(token=token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
