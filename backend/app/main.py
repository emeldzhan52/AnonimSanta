"""Точка входа: FastAPI и бот (polling в dev) в одном процессе."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from aiogram import Bot, Dispatcher
from fastapi import FastAPI

from app.api import api_router
from app.bot.setup import COMMANDS, create_bot, create_dispatcher
from app.config import get_settings
from app.db.session import SessionFactory, engine

logger = logging.getLogger(__name__)


async def _run_bot(bot: Bot, dp: Dispatcher) -> None:
    await bot.set_my_commands(COMMANDS)
    await dp.start_polling(bot, handle_signals=False)


def _log_polling_result(task: asyncio.Task[None]) -> None:
    if not task.cancelled() and task.exception() is not None:
        logger.error("Polling бота упал: %r. API продолжает работать.", task.exception())


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    polling_task: asyncio.Task[None] | None = None
    bot: Bot | None = None

    if settings.run_bot and settings.bot_token:
        bot = create_bot(settings.bot_token)
        dp = create_dispatcher(SessionFactory, settings)
        polling_task = asyncio.create_task(_run_bot(bot, dp), name="bot-polling")
        polling_task.add_done_callback(_log_polling_result)
        logger.info("Бот запущен в режиме polling")
    else:
        logger.warning("BOT_TOKEN не задан или RUN_BOT=false: бот не запускается, работает только API")

    try:
        yield
    finally:
        if polling_task is not None:
            polling_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await polling_task
        if bot is not None:
            await bot.session.close()
        await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(title="Тайный Санта", lifespan=lifespan)
    app.include_router(api_router)
    return app


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
app = create_app()
