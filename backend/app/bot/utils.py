from aiogram import Bot

from app.config import Settings


async def get_bot_username(bot: Bot, settings: Settings) -> str:
    return settings.bot_username.lstrip("@") or (await bot.me()).username or ""
