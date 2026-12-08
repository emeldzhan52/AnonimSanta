"""Сценарии игры: создание, вступление, списки, закрытие регистрации.

Как и repo.py, функции делают только flush; commit — за вызывающим кодом.
"""

import enum
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Game, GameStatus, Participant
from app.services import repo
from app.services.draw import (
    MIN_PARTICIPANTS,
    AlreadyDrawn,
    GameNotFound,
    NotEnoughParticipants,
    NotOwner,
    draw_game,
)

TITLE_MAX_LENGTH = 64


class InvalidTitle(ValueError):
    """Пустое или слишком длинное название игры."""


def normalize_title(raw: str) -> str:
    title = " ".join(raw.split())
    if not title or len(title) > TITLE_MAX_LENGTH:
        raise InvalidTitle(raw)
    return title


async def create_game_with_owner(session: AsyncSession, owner_id: int, title: str) -> Game:
    """Создаёт игру и сразу добавляет организатора участником."""
    game = await repo.create_game(session, owner_id, normalize_title(title))
    await repo.add_participant(session, game.id, owner_id)
    return game


class JoinStatus(enum.StrEnum):
    JOINED = "joined"
    ALREADY_JOINED = "already_joined"
    NOT_FOUND = "not_found"
    CLOSED = "closed"


@dataclass(frozen=True)
class JoinResult:
    status: JoinStatus
    game: Game | None = None
    participants_count: int = 0


async def count_participants(session: AsyncSession, game_id: int) -> int:
    count = await session.scalar(
        select(func.count()).select_from(Participant).where(Participant.game_id == game_id)
    )
    return count or 0


async def join_game(session: AsyncSession, invite_code: str, user_id: int) -> JoinResult:
    """Вступление по ссылке-приглашению."""
    game = await repo.get_game_by_code(session, invite_code)
    if game is None:
        return JoinResult(JoinStatus.NOT_FOUND)
    already = await session.scalar(
        select(Participant.id).where(Participant.game_id == game.id, Participant.user_id == user_id)
    )
    if already is not None:
        return JoinResult(JoinStatus.ALREADY_JOINED, game)
    if game.status is not GameStatus.REGISTRATION:
        return JoinResult(JoinStatus.CLOSED, game)
    _, created = await repo.add_participant(session, game.id, user_id)
    status = JoinStatus.JOINED if created else JoinStatus.ALREADY_JOINED
    return JoinResult(status, game, await count_participants(session, game.id))


@dataclass(frozen=True)
class UserGame:
    game: Game
    is_owner: bool
    participants_count: int


async def list_user_games(session: AsyncSession, user_id: int) -> list[UserGame]:
    """Игры, где пользователь участник, от новых к старым."""
    counts = select(Participant.game_id, func.count().label("n")).group_by(Participant.game_id).subquery()
    rows = await session.execute(
        select(Game, counts.c.n)
        .join(Participant, Participant.game_id == Game.id)
        .join(counts, counts.c.game_id == Game.id)
        .where(Participant.user_id == user_id)
        .order_by(Game.created_at.desc(), Game.id.desc())
    )
    return [UserGame(game, game.owner_id == user_id, n) for game, n in rows.all()]


async def get_owned_game(session: AsyncSession, game_id: int, user_id: int) -> Game:
    game = await session.get(Game, game_id)
    if game is None:
        raise GameNotFound(game_id)
    if game.owner_id != user_id:
        raise NotOwner(game_id)
    return game


async def list_participants_for_owner(
    session: AsyncSession, game_id: int, user_id: int
) -> tuple[Game, list[Participant]]:
    """Участники игры; видит только организатор."""
    game = await get_owned_game(session, game_id, user_id)
    return game, await repo.list_participants(session, game_id)


async def check_can_close(session: AsyncSession, game_id: int, user_id: int) -> tuple[Game, int]:
    """Проверки перед подтверждением «Точно?». Возвращает игру и число участников."""
    game = await get_owned_game(session, game_id, user_id)
    if game.status is not GameStatus.REGISTRATION:
        raise AlreadyDrawn(game_id)
    count = await count_participants(session, game_id)
    if count < MIN_PARTICIPANTS:
        raise NotEnoughParticipants(count)
    return game, count


async def close_registration(
    session: AsyncSession, game_id: int, user_id: int
) -> tuple[Game, list[Participant]]:
    """Проводит жеребьёвку и возвращает игру и участников для рассылки."""
    await draw_game(session, game_id, user_id)
    game = await session.get(Game, game_id)
    if game is None:  # pragma: no cover — draw_game уже проверил существование
        raise GameNotFound(game_id)
    return game, await repo.list_participants(session, game_id)
