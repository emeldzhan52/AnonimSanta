"""Жеребьёвка (см. PROJECT.md, «Алгоритм распределения»).

Участники перемешиваются криптографически стойким ГСЧ и выстраиваются в один цикл
p[0] → p[1] → … → p[n-1] → p[0]. Так никто не дарит себе, у каждого ровно один
даритель и один получатель, а при n ≥ 3 нет взаимных пар.
"""

import secrets
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.attributes import set_committed_value

from app.db.models import Assignment, Game, GameStatus, Participant

# При 3 участниках каждый вычисляет своего Санту: это единственный, кто не он и не его подопечный.
MIN_PARTICIPANTS = 4

_rng = secrets.SystemRandom()


class DrawError(Exception):
    """Базовое исключение жеребьёвки."""


class GameNotFound(DrawError):
    pass


class NotOwner(DrawError):
    """Жеребьёвку запускает не владелец игры."""


class AlreadyDrawn(DrawError):
    """Регистрация уже закрыта, распределение уже есть."""


class NotEnoughParticipants(DrawError):
    def __init__(self, count: int, required: int = MIN_PARTICIPANTS) -> None:
        super().__init__(f"Участников {count}, нужно минимум {required}")
        self.count = count
        self.required = required


def build_cycle(user_ids: list[int]) -> dict[int, int]:
    """Случайный один цикл: {santa_id: recipient_id}. Исходный список не меняется."""
    if len(set(user_ids)) != len(user_ids):
        raise ValueError("user_ids содержит повторы")
    if len(user_ids) < 2:
        raise ValueError("Для цикла нужно минимум 2 участника")
    order = list(user_ids)
    _rng.shuffle(order)
    return {santa: order[(i + 1) % len(order)] for i, santa in enumerate(order)}


async def draw_game(session: AsyncSession, game_id: int, requested_by: int) -> list[Assignment]:
    """Закрывает регистрацию и распределяет подопечных.

    Изменения делаются атомарно (во вложенной транзакции) и сбрасываются через flush;
    commit — за вызывающим кодом. Повторный вызов падает с AlreadyDrawn и ничего не создаёт.
    """
    # FOR UPDATE блокирует строку игры в PostgreSQL; в SQLite игнорируется,
    # там от гонок защищает условный UPDATE ниже и уникальные ограничения.
    game = await session.scalar(
        select(Game).where(Game.id == game_id).with_for_update().execution_options(populate_existing=True)
    )
    if game is None:
        raise GameNotFound(game_id)
    if game.owner_id != requested_by:
        raise NotOwner(game_id)
    if game.status is not GameStatus.REGISTRATION:
        raise AlreadyDrawn(game_id)

    user_ids = list(
        await session.scalars(
            select(Participant.user_id).where(Participant.game_id == game_id).order_by(Participant.id)
        )
    )
    if len(user_ids) < MIN_PARTICIPANTS:
        raise NotEnoughParticipants(len(user_ids))

    cycle = build_cycle(user_ids)
    drawn_at = datetime.now(UTC)

    async with session.begin_nested():
        # Сравнить-и-установить: если параллельный вызов уже перевёл игру в drawn,
        # строка не обновится.
        result = await session.execute(
            update(Game)
            .where(Game.id == game_id, Game.status == GameStatus.REGISTRATION)
            .values(status=GameStatus.DRAWN, drawn_at=drawn_at)
            .execution_options(synchronize_session=False)
        )
        if cast(CursorResult[Any], result).rowcount != 1:
            raise AlreadyDrawn(game_id)
        assignments = [
            Assignment(game_id=game_id, santa_id=santa, recipient_id=recipient)
            for santa, recipient in cycle.items()
        ]
        session.add_all(assignments)

    # В БД значения уже записаны UPDATE'ом: обновляем объект, не помечая его изменённым.
    set_committed_value(game, "status", GameStatus.DRAWN)
    set_committed_value(game, "drawn_at", drawn_at)
    return assignments
