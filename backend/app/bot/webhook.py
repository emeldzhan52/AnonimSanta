"""Webhook-режим бота: Telegram шлёт апдейты POST-запросом на PUBLIC_URL/webhook.

Подлинность проверяется секретом из заголовка X-Telegram-Bot-Api-Secret-Token
(его задаём сами при setWebhook). Апдейт обрабатывается в фоне, а Telegram сразу
получает 200 — иначе долгие обработчики (рассылка) вызывали бы повторную доставку.
"""

import asyncio
import hmac
import logging
from dataclasses import dataclass, field
from typing import Annotated, Any

from aiogram import Bot, Dispatcher
from aiogram.exceptions import TelegramNetworkError, TelegramServerError
from aiogram.types import Update
from fastapi import APIRouter, Header, HTTPException, Request, status

from app.bot.setup import COMMANDS
from app.config import Settings

logger = logging.getLogger(__name__)

WEBHOOK_PATH = "/webhook"
DRAIN_SECONDS = 10
SETUP_ATTEMPTS = 8
SETUP_MAX_DELAY = 60.0


@dataclass
class BotRuntime:
    bot: Bot
    dp: Dispatcher
    secret: str
    tasks: set[asyncio.Task[Any]] = field(default_factory=set)

    def feed(self, update: Update) -> None:
        task = asyncio.create_task(self.dp.feed_update(self.bot, update))
        self.tasks.add(task)
        task.add_done_callback(self._done)

    def _done(self, task: asyncio.Task[Any]) -> None:
        self.tasks.discard(task)
        if not task.cancelled() and task.exception() is not None:
            logger.error("Апдейт из webhook не обработан", exc_info=task.exception())

    async def drain(self) -> None:
        """Дождаться апдейтов в обработке (при остановке сервера), но не дольше DRAIN_SECONDS."""
        if self.tasks:
            await asyncio.wait(self.tasks, timeout=DRAIN_SECONDS)


def webhook_url(settings: Settings) -> str:
    return settings.public_url.rstrip("/") + WEBHOOK_PATH


async def setup_webhook(bot: Bot, dp: Dispatcher, settings: Settings, *, first_delay: float = 2.0) -> None:
    """Зарегистрировать webhook в Telegram; при сетевых сбоях — повторы с растущей паузой."""
    delay = first_delay
    for attempt in range(1, SETUP_ATTEMPTS + 1):
        try:
            await bot.set_my_commands(COMMANDS)
            await bot.set_webhook(
                url=webhook_url(settings),
                secret_token=settings.webhook_secret,
                allowed_updates=dp.resolve_used_update_types(),
            )
        except (TelegramNetworkError, TelegramServerError) as exc:
            if attempt == SETUP_ATTEMPTS:
                raise
            logger.warning(
                "Не удалось установить webhook (попытка %d): %r. Повтор через %.0f с",
                attempt,
                exc,
                delay,
            )
            await asyncio.sleep(delay)
            delay = min(delay * 2, SETUP_MAX_DELAY)
        else:
            logger.info("Webhook установлен: %s", webhook_url(settings))
            return


router = APIRouter()


@router.post(WEBHOOK_PATH, include_in_schema=False)
async def telegram_webhook(
    request: Request,
    secret: Annotated[str | None, Header(alias="X-Telegram-Bot-Api-Secret-Token")] = None,
) -> dict[str, bool]:
    runtime: BotRuntime | None = getattr(request.app.state, "bot_runtime", None)
    if runtime is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND)
    if secret is None or not hmac.compare_digest(secret, runtime.secret):
        logger.warning("Запрос на /webhook с неверным секретом от %s", request.client)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED)
    update = Update.model_validate(await request.json(), context={"bot": runtime.bot})
    runtime.feed(update)
    return {"ok": True}
