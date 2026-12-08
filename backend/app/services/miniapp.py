"""Логика Mini App: игра, колесо, вращение, подопечный.

Пользователь видит только свою пару и имена участников — без ID и без того, кто чей Санта.
"""

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Assignment, Game, GameStatus, Participant, User
from app.services.draw import GameNotFound
from app.services.games import count_participants


class MiniAppError(Exception):
    pass


class NotParticipant(MiniAppError):
    """Пользователь не участвует в игре."""


class NotDrawn(MiniAppError):
    """Жеребьёвка ещё не проведена."""


class NotSpun(MiniAppError):
    """Пользователь ещё не крутил колесо."""


@dataclass(frozen=True)
class GameView:
    id: int
    title: str
    status: GameStatus
    is_owner: bool
    participants_count: int
    spun: bool


@dataclass(frozen=True)
class SpinResult:
    recipient_name: str
    target_index: int
    spun_at: datetime


async def _load(session: AsyncSession, game_id: int, user_id: int) -> tuple[Game, Participant]:
    game = await session.get(Game, game_id)
    if game is None:
        raise GameNotFound(game_id)
    participant = await session.scalar(
        select(Participant).where(Participant.game_id == game_id, Participant.user_id == user_id)
    )
    if participant is None:
        raise NotParticipant(game_id)
    return game, participant


def _require_drawn(game: Game) -> None:
    if game.status is GameStatus.REGISTRATION:
        raise NotDrawn(game.id)


async def get_game_view(session: AsyncSession, game_id: int, user_id: int) -> GameView:
    game, participant = await _load(session, game_id, user_id)
    return GameView(
        id=game.id,
        title=game.title,
        status=game.status,
        is_owner=game.owner_id == user_id,
        participants_count=await count_participants(session, game_id),
        spun=participant.spun_at is not None,
    )


async def _wheel_entries(session: AsyncSession, game_id: int, user_id: int) -> list[tuple[int, str]]:
    """(user_id, имя) всех участников, кроме самого пользователя. Порядок стабилен: по порядку вступления."""
    rows = await session.execute(
        select(User.id, User.first_name)
        .join(Participant, Participant.user_id == User.id)
        .where(Participant.game_id == game_id, Participant.user_id != user_id)
        .order_by(Participant.id)
    )
    return [(uid, name) for uid, name in rows.all()]


async def get_wheel(session: AsyncSession, game_id: int, user_id: int) -> list[str]:
    game, _ = await _load(session, game_id, user_id)
    _require_drawn(game)
    return [name for _, name in await _wheel_entries(session, game_id, user_id)]


async def _result(session: AsyncSession, game_id: int, user_id: int, spun_at: datetime) -> SpinResult:
    recipient_id = await session.scalar(
        select(Assignment.recipient_id).where(Assignment.game_id == game_id, Assignment.santa_id == user_id)
    )
    if recipient_id is None:  # участник без пары — данные повреждены
        raise NotDrawn(game_id)
    entries = await _wheel_entries(session, game_id, user_id)
    index = next(i for i, (uid, _) in enumerate(entries) if uid == recipient_id)
    return SpinResult(recipient_name=entries[index][1], target_index=index, spun_at=spun_at)


async def spin(session: AsyncSession, game_id: int, user_id: int) -> SpinResult:
    """Отмечает вращение и возвращает подопечного. Идемпотентно: повторный вызов — тот же ответ."""
    game, participant = await _load(session, game_id, user_id)
    _require_drawn(game)
    if participant.spun_at is None:
        # Условный UPDATE: при двух одновременных запросах spun_at выставится один раз.
        await session.execute(
            update(Participant)
            .where(Participant.id == participant.id, Participant.spun_at.is_(None))
            .values(spun_at=datetime.now(UTC))
            .execution_options(synchronize_session=False)
        )
        await session.refresh(participant, ["spun_at"])
    if participant.spun_at is None:  # pragma: no cover — UPDATE выше гарантирует значение
        raise NotSpun(game_id)
    return await _result(session, game_id, user_id, participant.spun_at)


async def get_recipient(session: AsyncSession, game_id: int, user_id: int) -> SpinResult:
    game, participant = await _load(session, game_id, user_id)
    _require_drawn(game)
    if participant.spun_at is None:
        raise NotSpun(game_id)
    return await _result(session, game_id, user_id, participant.spun_at)
