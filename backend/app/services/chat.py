"""Анонимная переписка Санта ↔ подопечный.

Пару определяют только записи assignments: написать можно лишь своему подопечному
или своему Санте. Данные отправителя адресату не передаются — это забота бота,
сервис возвращает только ID адресата для доставки.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Assignment, Game, GameStatus, Message, MessageDirection, Participant

MAX_MESSAGE_LENGTH = 1000
RATE_LIMIT = timedelta(seconds=3)


class ChatError(Exception):
    pass


class ChatGameNotFound(ChatError):
    """Игры нет, пользователь в ней не участвует или жеребьёвки ещё не было."""


class TooLong(ChatError):
    pass


class RateLimited(ChatError):
    def __init__(self, retry_after: float) -> None:
        super().__init__(f"Подожди {retry_after:.1f} с")
        self.retry_after = retry_after


@dataclass(frozen=True)
class ChatGame:
    id: int
    title: str


async def list_chat_games(session: AsyncSession, user_id: int) -> list[ChatGame]:
    """Игры пользователя, где жеребьёвка уже проведена (переписка доступна), от новых к старым."""
    rows = await session.execute(
        select(Game.id, Game.title)
        .join(Participant, Participant.game_id == Game.id)
        .where(Participant.user_id == user_id, Game.status != GameStatus.REGISTRATION)
        .order_by(Game.created_at.desc(), Game.id.desc())
    )
    return [ChatGame(gid, title) for gid, title in rows.all()]


async def get_chat_game(session: AsyncSession, game_id: int, user_id: int) -> ChatGame:
    for game in await list_chat_games(session, user_id):
        if game.id == game_id:
            return game
    raise ChatGameNotFound(game_id)


async def resolve_peer(
    session: AsyncSession, game_id: int, user_id: int, direction: MessageDirection
) -> int:
    """ID адресата: подопечный (santa_to_recipient) или Санта (recipient_to_santa)."""
    if direction is MessageDirection.SANTA_TO_RECIPIENT:
        stmt = select(Assignment.recipient_id).where(
            Assignment.game_id == game_id, Assignment.santa_id == user_id
        )
    else:
        stmt = select(Assignment.santa_id).where(
            Assignment.game_id == game_id, Assignment.recipient_id == user_id
        )
    peer = await session.scalar(stmt)
    if peer is None:
        raise ChatGameNotFound(game_id)
    return peer


def _as_utc(dt: datetime) -> datetime:
    # SQLite возвращает время без часового пояса; записываем всегда в UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


async def check_can_send(
    session: AsyncSession,
    user_id: int,
    text: str,
    now: datetime | None = None,
    max_length: int = MAX_MESSAGE_LENGTH,
) -> None:
    """Проверяет длину и частоту (не чаще RATE_LIMIT). Бросает TooLong / RateLimited."""
    if len(text) > max_length:
        raise TooLong(len(text))
    last = await session.scalar(
        select(func.max(Message.created_at)).where(Message.from_user_id == user_id)
    )
    if last is not None:
        now = now or datetime.now(UTC)
        elapsed = now - _as_utc(last)
        if elapsed < RATE_LIMIT:
            raise RateLimited((RATE_LIMIT - elapsed).total_seconds())


async def record_message(
    session: AsyncSession,
    game_id: int,
    from_user_id: int,
    to_user_id: int,
    direction: MessageDirection,
    text: str,
    now: datetime | None = None,
) -> Message:
    message = Message(
        game_id=game_id,
        from_user_id=from_user_id,
        to_user_id=to_user_id,
        direction=direction,
        text=text,
        created_at=now or datetime.now(UTC),
    )
    session.add(message)
    await session.flush()
    return message
