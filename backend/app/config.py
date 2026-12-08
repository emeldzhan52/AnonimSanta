"""Настройки приложения из переменных окружения и файла .env."""

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# .env лежит в корне репозитория, на уровень выше backend/
ROOT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    bot_token: str = ""
    bot_username: str = ""
    webapp_url: str = "http://localhost:5173"
    database_url: str = "sqlite+aiosqlite:///./santa.db"
    # Режим разработки: разрешает заголовок «Authorization: debug <user_id>» без Telegram.
    # В проде обязательно false — иначе любой может представиться кем угодно.
    debug: bool = False
    log_level: str = "INFO"
    # Сколько живёт initData от Telegram.
    init_data_max_age_seconds: int = 24 * 60 * 60
    # Запускать ли бота внутри процесса FastAPI.
    run_bot: bool = True
    # polling — для разработки; webhook — в проде (Telegram сам шлёт апдейты на PUBLIC_URL/webhook).
    bot_mode: Literal["polling", "webhook"] = "polling"
    # Публичный HTTPS-адрес сервера, например https://santa.example.com (для webhook).
    public_url: str = ""
    # Секрет, который Telegram присылает в заголовке X-Telegram-Bot-Api-Secret-Token.
    webhook_secret: str = ""
    # Пауза между сообщениями рассылки (Telegram: не больше ~30 сообщений в секунду).
    broadcast_delay: float = 0.05

    @model_validator(mode="after")
    def _check_webhook(self) -> Self:
        if self.bot_mode == "webhook" and self.run_bot and self.bot_token:
            if not self.public_url.startswith("https://"):
                raise ValueError("BOT_MODE=webhook: PUBLIC_URL должен начинаться с https://")
            if not re.fullmatch(r"[A-Za-z0-9_-]{16,256}", self.webhook_secret):
                raise ValueError(
                    "BOT_MODE=webhook: WEBHOOK_SECRET — 16–256 символов из A-Z, a-z, 0-9, _ и - "
                    "(например, вывод `openssl rand -hex 32`)"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
