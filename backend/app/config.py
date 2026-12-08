"""Настройки приложения из переменных окружения и файла .env."""

from functools import lru_cache
from pathlib import Path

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
    debug: bool = True
    # Запускать ли polling бота внутри процесса FastAPI (в dev — да).
    run_bot: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
