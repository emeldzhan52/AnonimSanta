"""Доступ к данным: пользователи, игры, участники.

Функции не делают commit, только flush: транзакцией управляет вызывающий код
(одна транзакция на апдейт бота или HTTP-запрос).
"""

import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Game, Participant, User

INVITE_CODE_BYTES = 6  # token_urlsafe(6) → 8 символов [A-Za-z0-9_-]
_INVITE_CODE_ATTEMPTS = 10


class InviteCodeGenerationError(RuntimeError):
    """Не удалось подобрать уникальный invite_code."""


async def get_user(session: AsyncSession, user_id: int) -> User | None:
    return await session.get(User, user_id)


async def get_or_create_user(
    session: AsyncSession, user_id: int, first_name: str, username: str | None = None
) -> User:
    """Возвращает пользователя по Telegram ID, создаёт его или обновляет имя и username."""
    user = await session.get(User, user_id)
    if user is None:
        user = User(id=user_id, first_name=first_name, username=username)
        try:
            async with session.begin_nested():
                session.add(user)
        except IntegrityError:
            # Параллельный апдейт успел создать того же пользователя.
            user = await session.get(User, user_id, populate_existing=True)
            if user is None:  # pragma: no cover
                raise
        else:
            return user
    if user.first_name != first_name or user.username != username:
        user.first_name = first_name
        user.username = username
        await session.flush()
    return user


def generate_invite_code() -> str:
    return secrets.token_urlsafe(INVITE_CODE_BYTES)


async def create_game(session: AsyncSession, owner_id: int, title: str) -> Game:
    """Создаёт игру с уникальным коротким invite_code. Владельца участником не добавляет."""
    for _ in range(_INVITE_CODE_ATTEMPTS):
        code = generate_invite_code()
        if await get_game_by_code(session, code) is not None:
            continue
        game = Game(owner_id=owner_id, title=title, invite_code=code)
        try:
            async with session.begin_nested():
                session.add(game)
        except IntegrityError:
            if await get_game_by_code(session, code) is None:
                raise  # нарушен не invite_code, а, например, внешний ключ владельца
            continue  # код заняли между проверкой и вставкой — пробуем другой
        return game
    raise InviteCodeGenerationError("Не удалось сгенерировать уникальный invite_code")


async def get_game_by_code(session: AsyncSession, invite_code: str) -> Game | None:
    return await session.scalar(select(Game).where(Game.invite_code == invite_code))


async def _get_participant(session: AsyncSession, game_id: int, user_id: int) -> Participant | None:
    return await session.scalar(
        select(Participant).where(Participant.game_id == game_id, Participant.user_id == user_id)
    )


async def add_participant(session: AsyncSession, game_id: int, user_id: int) -> tuple[Participant, bool]:
    """Добавляет пользователя в игру. Идемпотентно: возвращает (участник, создан_ли_сейчас)."""
    existing = await _get_participant(session, game_id, user_id)
    if existing is not None:
        return existing, False
    participant = Participant(game_id=game_id, user_id=user_id)
    try:
        async with session.begin_nested():
            session.add(participant)
    except IntegrityError:
        existing = await _get_participant(session, game_id, user_id)
        if existing is None:
            raise  # нарушен не уникальный ключ, а, например, внешний
        return existing, False
    return participant, True


async def list_participants(session: AsyncSession, game_id: int) -> list[Participant]:
    """Участники игры в порядке вступления, с загруженным user."""
    result = await session.scalars(
        select(Participant)
        .where(Participant.game_id == game_id)
        .options(selectinload(Participant.user))
        .order_by(Participant.joined_at, Participant.id)
    )
    return list(result)
