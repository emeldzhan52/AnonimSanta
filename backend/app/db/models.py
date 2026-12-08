"""Модели БД (см. PROJECT.md, «Модель данных»)."""

import enum
from datetime import datetime

from sqlalchemy import BigInteger, DateTime, Enum, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

__all__ = [
    "Assignment",
    "Base",
    "Game",
    "GameStatus",
    "Message",
    "MessageDirection",
    "Participant",
    "User",
]


class GameStatus(enum.StrEnum):
    REGISTRATION = "registration"
    DRAWN = "drawn"
    FINISHED = "finished"


class MessageDirection(enum.StrEnum):
    SANTA_TO_RECIPIENT = "santa_to_recipient"
    RECIPIENT_TO_SANTA = "recipient_to_santa"


def _str_enum(enum_cls: type[enum.StrEnum], name: str) -> Enum:
    # Храним значения ("registration"), а не имена членов; без нативного типа,
    # чтобы схема одинаково работала в SQLite и PostgreSQL.
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=32,
        values_callable=lambda e: [m.value for m in e],
        validate_strings=True,
    )


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class User(Base):
    __tablename__ = "users"

    # Telegram ID, не автоинкремент.
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    first_name: Mapped[str] = mapped_column(String(256))
    username: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = _now()


class Game(Base):
    __tablename__ = "games"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(128))
    invite_code: Mapped[str] = mapped_column(String(32), unique=True)
    owner_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[GameStatus] = mapped_column(
        _str_enum(GameStatus, "game_status"),
        default=GameStatus.REGISTRATION,
        server_default=GameStatus.REGISTRATION.value,
    )
    created_at: Mapped[datetime] = _now()
    drawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped[User] = relationship(lazy="raise")


class Participant(Base):
    __tablename__ = "participants"
    __table_args__ = (UniqueConstraint("game_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    joined_at: Mapped[datetime] = _now()
    # NULL — участник ещё не крутил колесо.
    spun_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(lazy="raise")


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (
        UniqueConstraint("game_id", "santa_id"),
        UniqueConstraint("game_id", "recipient_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    santa_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    recipient_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    game_id: Mapped[int] = mapped_column(ForeignKey("games.id", ondelete="CASCADE"), index=True)
    from_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    to_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    direction: Mapped[MessageDirection] = mapped_column(
        _str_enum(MessageDirection, "message_direction")
    )
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
