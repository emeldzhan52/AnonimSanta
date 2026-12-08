"""Фейковый Telegram: перехватывает запросы бота вместо отправки в API."""

import itertools
from collections.abc import AsyncGenerator
from datetime import datetime
from typing import Any, cast

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.exceptions import TelegramForbiddenError
from aiogram.methods import (
    AnswerCallbackQuery,
    CopyMessage,
    EditMessageText,
    GetMe,
    SendMessage,
    TelegramMethod,
)
from aiogram.types import CallbackQuery, Chat, Message, MessageEntity, MessageId, Update, User

BOT_USER = User(id=42, is_bot=True, first_name="Санта", username="santa_test_bot")


class FakeTelegram(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []
        self.blocked: set[int] = set()  # chat_id, которые «заблокировали» бота
        self._ids = itertools.count(1000)

    async def make_request(self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None) -> Any:
        if isinstance(method, SendMessage | CopyMessage) and method.chat_id in self.blocked:
            raise TelegramForbiddenError(
                method=cast(TelegramMethod[Any], method), message="Forbidden: bot was blocked by the user"
            )
        self.requests.append(method)
        if isinstance(method, GetMe):
            return BOT_USER
        if isinstance(method, CopyMessage):
            return MessageId(message_id=next(self._ids))
        if isinstance(method, SendMessage | EditMessageText):
            return Message(
                message_id=next(self._ids),
                date=datetime.now(),
                chat=Chat(id=method.chat_id or 0, type="private"),
                from_user=BOT_USER,
                text=method.text,
            )
        return True

    async def stream_content(self, *args: Any, **kwargs: Any) -> AsyncGenerator[bytes, None]:
        yield b""

    async def close(self) -> None:
        pass

    # --- удобства для проверок ---

    def sent(self, chat_id: int | None = None) -> list[SendMessage]:
        return [
            r
            for r in self.requests
            if isinstance(r, SendMessage) and (chat_id is None or r.chat_id == chat_id)
        ]

    def last_text(self, chat_id: int) -> str:
        return self.sent(chat_id)[-1].text

    def of_type[T](self, cls: type[T]) -> list[T]:
        return [r for r in self.requests if isinstance(r, cls)]

    def to_chat(self, chat_id: int) -> list[TelegramMethod[Any]]:
        """Все запросы, адресованные чату chat_id (сообщения и копии)."""
        return [r for r in self.requests if getattr(r, "chat_id", None) == chat_id]

    def clear(self) -> None:
        self.requests.clear()


_update_ids = itertools.count(1)


def tg_user(user_id: int, first_name: str, username: str | None = None) -> User:
    return User(id=user_id, is_bot=False, first_name=first_name, username=username)


def message_update(user: User, text: str) -> Update:
    entities = None
    if text.startswith("/"):
        entities = [MessageEntity(type="bot_command", offset=0, length=len(text.split(maxsplit=1)[0]))]
    return Update(
        update_id=next(_update_ids),
        message=Message(
            message_id=next(_update_ids),
            date=datetime.now(),
            chat=Chat(id=user.id, type="private"),
            from_user=user,
            text=text,
            entities=entities,
        ),
    )


def content_update(user: User, **fields: Any) -> Update:
    """Сообщение с произвольным содержимым (photo, sticker, caption, voice…)."""
    return Update(
        update_id=next(_update_ids),
        message=Message(
            message_id=next(_update_ids),
            date=datetime.now(),
            chat=Chat(id=user.id, type="private"),
            from_user=user,
            **fields,
        ),
    )


def callback_update(user: User, data: str) -> Update:
    return Update(
        update_id=next(_update_ids),
        callback_query=CallbackQuery(
            id=str(next(_update_ids)),
            from_user=user,
            chat_instance="ci",
            data=data,
            message=Message(
                message_id=next(_update_ids),
                date=datetime.now(),
                chat=Chat(id=user.id, type="private"),
                from_user=BOT_USER,
                text="…",
            ),
        ),
    )


def alerts(tg: FakeTelegram) -> list[str]:
    return [r.text or "" for r in tg.of_type(AnswerCallbackQuery) if r.show_alert]
