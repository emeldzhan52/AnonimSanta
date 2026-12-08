import re

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Assignment, Game, GameStatus, Participant, User
from app.services import repo


async def count(session: AsyncSession, model: type) -> int:
    return await session.scalar(select(func.count()).select_from(model))


# --- пользователи ---


async def test_get_or_create_user_creates(session: AsyncSession) -> None:
    user = await repo.get_or_create_user(session, 100, "Аня", "anya")
    await session.commit()
    assert (user.id, user.first_name, user.username) == (100, "Аня", "anya")
    assert user.created_at is not None
    assert await count(session, User) == 1


async def test_get_or_create_user_is_idempotent_and_updates_profile(session: AsyncSession) -> None:
    await repo.get_or_create_user(session, 100, "Аня", "anya")
    same = await repo.get_or_create_user(session, 100, "Анна", None)
    await session.commit()
    assert same.first_name == "Анна"
    assert same.username is None
    assert await count(session, User) == 1


# --- игры ---


async def test_create_game(session: AsyncSession) -> None:
    owner = await repo.get_or_create_user(session, 1, "Организатор")
    game = await repo.create_game(session, owner.id, "Новый год 🎄")
    await session.commit()
    await session.refresh(game)

    assert game.id is not None
    assert game.title == "Новый год 🎄"
    assert game.owner_id == owner.id
    assert game.status is GameStatus.REGISTRATION
    assert game.drawn_at is None
    assert game.created_at is not None
    assert re.fullmatch(r"[A-Za-z0-9_-]{8}", game.invite_code)
    # Организатор участником автоматически не становится — это решает сценарий бота.
    assert await count(session, Participant) == 0


async def test_create_game_codes_are_unique(session: AsyncSession) -> None:
    await repo.get_or_create_user(session, 1, "Организатор")
    games = [await repo.create_game(session, 1, f"Игра {i}") for i in range(50)]
    await session.commit()
    assert len({g.invite_code for g in games}) == 50


async def test_create_game_retries_on_code_collision(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await repo.get_or_create_user(session, 1, "Организатор")
    codes = iter(["AAAAAAAA", "AAAAAAAA", "BBBBBBBB"])
    monkeypatch.setattr(repo, "generate_invite_code", lambda: next(codes))

    first = await repo.create_game(session, 1, "Первая")
    second = await repo.create_game(session, 1, "Вторая")
    await session.commit()
    assert (first.invite_code, second.invite_code) == ("AAAAAAAA", "BBBBBBBB")


async def test_create_game_gives_up_after_many_collisions(
    session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    await repo.get_or_create_user(session, 1, "Организатор")
    monkeypatch.setattr(repo, "generate_invite_code", lambda: "SAMECODE")
    await repo.create_game(session, 1, "Первая")
    with pytest.raises(repo.InviteCodeGenerationError):
        await repo.create_game(session, 1, "Вторая")


async def test_create_game_unknown_owner_fails(session: AsyncSession) -> None:
    with pytest.raises(IntegrityError):
        await repo.create_game(session, 999, "Без владельца")


async def test_game_status_stored_as_value(session: AsyncSession) -> None:
    await repo.get_or_create_user(session, 1, "Организатор")
    game = await repo.create_game(session, 1, "Игра")
    await session.commit()
    raw = await session.scalar(text("SELECT status FROM games WHERE id = :id"), {"id": game.id})
    assert raw == "registration"


async def test_get_game_by_code(session: AsyncSession) -> None:
    await repo.get_or_create_user(session, 1, "Организатор")
    game = await repo.create_game(session, 1, "Игра")
    await session.commit()
    assert await repo.get_game_by_code(session, game.invite_code) is game
    assert await repo.get_game_by_code(session, "nope") is None


# --- участники ---


@pytest.fixture
async def game(session: AsyncSession) -> Game:
    await repo.get_or_create_user(session, 1, "Организатор")
    g = await repo.create_game(session, 1, "Игра")
    await session.commit()
    return g


async def test_add_participant_is_idempotent(session: AsyncSession, game: Game) -> None:
    await repo.get_or_create_user(session, 2, "Боря")
    p1, created1 = await repo.add_participant(session, game.id, 2)
    p2, created2 = await repo.add_participant(session, game.id, 2)
    await session.commit()

    assert created1 is True
    assert created2 is False
    assert p1.id == p2.id
    assert p1.spun_at is None
    assert await count(session, Participant) == 1


async def test_add_participant_unknown_user_or_game_fails(session: AsyncSession, game: Game) -> None:
    with pytest.raises(IntegrityError):
        await repo.add_participant(session, game.id, 404)
    with pytest.raises(IntegrityError):
        await repo.add_participant(session, 404, 1)


async def test_list_participants(session: AsyncSession, game: Game) -> None:
    for uid, name in [(1, "Организатор"), (3, "Вика"), (2, "Боря")]:
        await repo.get_or_create_user(session, uid, name)
        await repo.add_participant(session, game.id, uid)
    other = await repo.create_game(session, 1, "Другая игра")
    await repo.add_participant(session, other.id, 2)
    await session.commit()

    participants = await repo.list_participants(session, game.id)
    assert [p.user.first_name for p in participants] == ["Организатор", "Вика", "Боря"]
    assert await repo.list_participants(session, 404) == []


# --- ограничения схемы ---


async def test_assignment_unique_constraints(session: AsyncSession, game: Game) -> None:
    game_id = game.id  # после rollback объект истекает, а ленивый доступ в async запрещён
    for uid in (2, 3):
        await repo.get_or_create_user(session, uid, f"U{uid}")
    session.add(Assignment(game_id=game_id, santa_id=1, recipient_id=2))
    await session.commit()

    session.add(Assignment(game_id=game_id, santa_id=1, recipient_id=3))  # тот же Санта
    with pytest.raises(IntegrityError):
        await session.commit()
    await session.rollback()

    session.add(Assignment(game_id=game_id, santa_id=3, recipient_id=2))  # тот же подопечный
    with pytest.raises(IntegrityError):
        await session.commit()
