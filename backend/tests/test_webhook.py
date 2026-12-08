"""Webhook-режим: проверка секрета, обработка апдейта, установка вебхука, валидация настроек."""

import asyncio
from collections.abc import AsyncIterator
from typing import Any

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramNetworkError
from aiogram.methods import SetMyCommands, SetWebhook, TelegramMethod
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot import texts
from app.bot.setup import create_dispatcher
from app.bot.webhook import BotRuntime, setup_webhook, webhook_url
from app.config import Settings
from app.main import create_app
from tests.fakes import FakeTelegram, message_update, tg_user

SECRET = "s3cr3t-Webhook_token-0123456789"


def webhook_settings(**kw: object) -> Settings:
    base = {
        "bot_token": "42:TEST",
        "bot_mode": "webhook",
        "public_url": "https://santa.example.com",
        "webhook_secret": SECRET,
        "broadcast_delay": 0,
        "run_bot": True,  # conftest выключает бота через окружение
    }
    return Settings(_env_file=None, **(base | kw))


@pytest.fixture
async def setup(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[tuple[AsyncClient, FakeTelegram, BotRuntime]]:
    settings = webhook_settings()
    tg = FakeTelegram()
    bot = Bot(token="42:TEST", session=tg)
    runtime = BotRuntime(bot, create_dispatcher(session_factory, settings), SECRET)
    app = create_app(settings)
    app.state.bot_runtime = runtime  # то, что делает lifespan в проде
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client, tg, runtime


def payload(text: str = "/start") -> dict[str, object]:
    update = message_update(tg_user(5, "Аня"), text)
    return update.model_dump(mode="json", exclude_none=True)


async def test_valid_secret_processes_update(setup) -> None:
    client, tg, runtime = setup
    response = await client.post(
        "/webhook", json=payload(), headers={"X-Telegram-Bot-Api-Secret-Token": SECRET}
    )
    assert response.status_code == 200
    await runtime.drain()
    assert tg.last_text(5) == texts.START


@pytest.mark.parametrize("headers", [{}, {"X-Telegram-Bot-Api-Secret-Token": "wrong"}])
async def test_bad_secret_rejected(setup, headers: dict[str, str]) -> None:
    client, tg, _ = setup
    response = await client.post("/webhook", json=payload(), headers=headers)
    assert response.status_code == 401
    await asyncio.sleep(0)
    assert tg.sent() == []


async def test_webhook_disabled_in_polling_mode() -> None:
    app = create_app(Settings(_env_file=None, bot_token="", bot_mode="polling"))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/webhook", json={})).status_code == 404


async def test_setup_webhook_sends_secret(session_factory: async_sessionmaker[AsyncSession]) -> None:
    settings = webhook_settings()
    tg = FakeTelegram()
    dp = create_dispatcher(session_factory, settings)
    await setup_webhook(Bot(token="42:TEST", session=tg), dp, settings)

    call = tg.of_type(SetWebhook)[0]
    assert call.url == "https://santa.example.com/webhook"
    assert call.secret_token == SECRET
    assert "message" in call.allowed_updates and "callback_query" in call.allowed_updates
    assert tg.of_type(SetMyCommands)


class FlakyTelegram(FakeTelegram):
    """Первые `failures` запросов падают с сетевой ошибкой."""

    def __init__(self, failures: int) -> None:
        super().__init__()
        self.failures = failures

    async def make_request(self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None) -> Any:
        if self.failures > 0:
            self.failures -= 1
            raise TelegramNetworkError(method=method, message="network down")
        return await super().make_request(bot, method, timeout)


async def test_setup_webhook_retries_network_errors(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    settings = webhook_settings()
    tg = FlakyTelegram(failures=2)
    dp = create_dispatcher(session_factory, settings)
    await setup_webhook(Bot(token="42:TEST", session=tg), dp, settings, first_delay=0)
    assert len(tg.of_type(SetWebhook)) == 1


def test_webhook_url_trailing_slash() -> None:
    assert webhook_url(webhook_settings(public_url="https://x.example/")) == "https://x.example/webhook"


@pytest.mark.parametrize(
    "kw",
    [
        {"public_url": ""},
        {"public_url": "http://santa.example.com"},
        {"webhook_secret": ""},
        {"webhook_secret": "short"},
        {"webhook_secret": "with spaces and !!! symbols"},
    ],
)
def test_webhook_settings_validated(kw: dict[str, str]) -> None:
    with pytest.raises(ValidationError):
        webhook_settings(**kw)


def test_polling_mode_needs_no_webhook_settings() -> None:
    Settings(_env_file=None, bot_token="42:TEST", bot_mode="polling")
