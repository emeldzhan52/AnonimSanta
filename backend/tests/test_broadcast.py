from typing import Any

import pytest
from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.methods import SendMessage

from app.bot import broadcast as broadcast_module
from app.bot.broadcast import broadcast
from tests.fakes import FakeTelegram


class FlakyTelegram(FakeTelegram):
    """Первый запрос к chat 2 — RetryAfter, chat 3 — «chat not found»."""

    def __init__(self) -> None:
        super().__init__()
        self.retried = False

    async def make_request(self, bot: Bot, method: Any, timeout: int | None = None) -> Any:
        if isinstance(method, SendMessage) and method.chat_id == 2 and not self.retried:
            self.retried = True
            raise TelegramRetryAfter(method=method, message="Too Many Requests", retry_after=1)
        if isinstance(method, SendMessage) and method.chat_id == 3:
            raise TelegramBadRequest(method=method, message="Bad Request: chat not found")
        return await super().make_request(bot, method, timeout)


async def test_broadcast_handles_errors_and_delays(monkeypatch: pytest.MonkeyPatch) -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    monkeypatch.setattr(broadcast_module.asyncio, "sleep", fake_sleep)
    tg = FlakyTelegram()
    tg.blocked.add(4)
    bot = Bot(token="42:TEST", session=tg)

    result = await broadcast(bot, [1, 2, 3, 4, 5], "Привет", delay=0.05)

    assert result.sent == [1, 2, 5]
    assert result.failed == [3, 4]
    assert sleeps.count(0.05) == 4  # пауза между каждым сообщением
    assert 1 in sleeps  # выждали retry_after
