"""Глобальный обработчик ошибок бота: лог с контекстом и вежливый ответ пользователю."""

import logging

from aiogram import Bot
from aiogram.types import ErrorEvent

from app.bot import texts
from app.bot.broadcast import send_safe

logger = logging.getLogger("app.bot.errors")


async def on_error(event: ErrorEvent, bot: Bot) -> bool:
    update = event.update
    user = None
    if update.message and update.message.from_user:
        user = update.message.from_user.id
    elif update.callback_query:
        user = update.callback_query.from_user.id
    logger.exception(
        "Ошибка при обработке update_id=%s от user_id=%s: %r",
        update.update_id,
        user,
        event.exception,
        exc_info=event.exception,
    )
    if update.callback_query:
        try:
            await update.callback_query.answer(texts.INTERNAL_ERROR, show_alert=True)
        except Exception:  # колбэк мог устареть — не страшно
            logger.debug("Не удалось ответить на callback после ошибки", exc_info=True)
    elif user is not None:
        await send_safe(bot, user, texts.INTERNAL_ERROR)
    return True  # ошибка обработана, polling продолжает работу
