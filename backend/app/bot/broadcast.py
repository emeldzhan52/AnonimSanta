"""Рассылка с паузой между сообщениями и обработкой ошибок доставки."""

import asyncio
import logging
from dataclasses import dataclass, field

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup

logger = logging.getLogger(__name__)


@dataclass
class BroadcastResult:
    sent: list[int] = field(default_factory=list)
    failed: list[int] = field(default_factory=list)


async def send_safe(
    bot: Bot, chat_id: int, text: str, reply_markup: InlineKeyboardMarkup | None = None
) -> bool:
    """Отправляет сообщение; False, если пользователь недоступен (заблокировал бота и т.п.)."""
    for attempt in range(2):
        try:
            await bot.send_message(chat_id, text, reply_markup=reply_markup)
            return True
        except TelegramRetryAfter as e:
            if attempt:
                break
            logger.warning("Лимит Telegram, ждём %s с", e.retry_after)
            await asyncio.sleep(e.retry_after)
        except TelegramAPIError as e:  # Forbidden: bot was blocked, Bad Request: chat not found…
            logger.info("Не удалось написать %s: %s", chat_id, e)
            return False
    return False


async def broadcast(
    bot: Bot,
    chat_ids: list[int],
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    delay: float = 0.05,
) -> BroadcastResult:
    result = BroadcastResult()
    for i, chat_id in enumerate(chat_ids):
        if i and delay:
            await asyncio.sleep(delay)
        ok = await send_safe(bot, chat_id, text, reply_markup)
        (result.sent if ok else result.failed).append(chat_id)
    return result
