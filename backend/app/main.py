"""Точка входа: FastAPI и бот в одном процессе (polling в dev, webhook в проде)."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from aiogram import Bot, Dispatcher
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import api_router
from app.bot.setup import COMMANDS, create_bot, create_dispatcher
from app.bot.webhook import BotRuntime, setup_webhook
from app.bot.webhook import router as webhook_router
from app.config import Settings, get_settings
from app.db.session import SessionFactory, engine
from app.logging_config import setup_logging

logger = logging.getLogger(__name__)


async def _run_polling(bot: Bot, dp: Dispatcher) -> None:
    await bot.set_my_commands(COMMANDS)
    await dp.start_polling(bot, handle_signals=False)


def _log_task_result(task: asyncio.Task[None]) -> None:
    if not task.cancelled() and task.exception() is not None:
        logger.error("Бот упал: %r. API продолжает работать.", task.exception())


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = app.state.settings
    bot_task: asyncio.Task[None] | None = None
    bot: Bot | None = None
    runtime: BotRuntime | None = None

    if settings.run_bot and settings.bot_token:
        bot = create_bot(settings.bot_token)
        dp = create_dispatcher(SessionFactory, settings)
        if settings.bot_mode == "webhook":
            runtime = BotRuntime(bot, dp, settings.webhook_secret)
            app.state.bot_runtime = runtime
            bot_task = asyncio.create_task(setup_webhook(bot, dp, settings), name="bot-webhook")
            bot_task.add_done_callback(_log_task_result)
            logger.info("Бот работает через webhook")
        else:
            bot_task = asyncio.create_task(_run_polling(bot, dp), name="bot-polling")
            bot_task.add_done_callback(_log_task_result)
            logger.info("Бот запущен в режиме polling")
    else:
        logger.warning("BOT_TOKEN не задан или RUN_BOT=false: бот не запускается, работает только API")

    try:
        yield
    finally:
        if bot_task is not None:
            bot_task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await bot_task
        if runtime is not None:
            # Webhook не удаляем: Telegram подержит апдейты, пока сервер перезапускается.
            await runtime.drain()
        if bot is not None:
            await bot.session.close()
        await engine.dispose()


def cors_origins(settings: Settings) -> list[str]:
    origins = {"http://localhost:5173"}
    parts = urlsplit(settings.webapp_url)
    if parts.scheme and parts.netloc:
        origins.add(f"{parts.scheme}://{parts.netloc}")
    return sorted(origins)


def create_app(settings: Settings | None = None) -> FastAPI:
    """settings передают тесты; по умолчанию — из окружения."""
    settings = settings or get_settings()
    app = FastAPI(title="Тайный Санта", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(settings),
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.include_router(api_router)
    app.include_router(webhook_router)
    app.add_exception_handler(Exception, _unhandled_error)
    return app


async def _unhandled_error(request: Request, exc: Exception) -> JSONResponse:
    """Любая непойманная ошибка: подробности — в лог, клиенту — общий ответ без деталей."""
    logger.exception("Необработанная ошибка: %s %s", request.method, request.url.path, exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Внутренняя ошибка сервера"})


setup_logging(get_settings().log_level)
app = create_app()
