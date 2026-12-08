from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, User
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services import repo


class DbSessionMiddleware(BaseMiddleware):
    """Одна сессия и одна транзакция на апдейт; заодно сохраняет/обновляет пользователя.

    Хендлер получает `session` и `db_user`. Commit — после успешного хендлера,
    при исключении — rollback.
    """

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with self.session_factory() as session:
            data["session"] = session
            tg_user: User | None = data.get("event_from_user")
            if tg_user is not None and not tg_user.is_bot:
                data["db_user"] = await repo.get_or_create_user(
                    session, tg_user.id, tg_user.first_name, tg_user.username
                )
            try:
                result = await handler(event, data)
            except Exception:
                await session.rollback()
                raise
            await session.commit()
            return result
