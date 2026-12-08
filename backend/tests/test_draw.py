import pytest
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Assignment, Game, GameStatus
from app.services import repo
from app.services.draw import (
    AlreadyDrawn,
    GameNotFound,
    NotEnoughParticipants,
    NotOwner,
    build_cycle,
    draw_game,
)

OWNER = 1


def assert_single_cycle(ids: list[int], cycle: dict[int, int]) -> None:
    n = len(ids)
    # Каждый ровно один раз даритель и ровно один раз получатель.
    assert sorted(cycle.keys()) == sorted(ids)
    assert sorted(cycle.values()) == sorted(ids)
    # Никто не дарит себе.
    assert all(santa != recipient for santa, recipient in cycle.items())
    # Граф — один цикл: из любой вершины за n шагов обходим всех и возвращаемся.
    start = ids[0]
    seen, current = [], start
    for _ in range(n):
        seen.append(current)
        current = cycle[current]
    assert current == start
    assert len(set(seen)) == n
    # Нет взаимных пар A→B и B→A.
    if n >= 3:
        assert all(cycle[recipient] != santa for santa, recipient in cycle.items())


# --- build_cycle ---


@pytest.mark.parametrize("n", [3, 4, 10, 100])
def test_build_cycle_properties(n: int) -> None:
    ids = [1000 + i for i in range(n)]
    for _ in range(50):  # случайность: проверяем много раз
        assert_single_cycle(ids, build_cycle(ids))


def test_build_cycle_does_not_mutate_input() -> None:
    ids = list(range(10))
    build_cycle(ids)
    assert ids == list(range(10))


def test_build_cycle_is_random() -> None:
    ids = list(range(10))
    results = {tuple(sorted(build_cycle(ids).items())) for _ in range(30)}
    assert len(results) > 1


@pytest.mark.parametrize("ids", [[], [1], [1, 2, 2]])
def test_build_cycle_rejects_bad_input(ids: list[int]) -> None:
    with pytest.raises(ValueError):
        build_cycle(ids)


# --- draw_game ---


async def make_game(session: AsyncSession, n_participants: int) -> tuple[int, list[int]]:
    await repo.get_or_create_user(session, OWNER, "Организатор")
    game = await repo.create_game(session, OWNER, "Игра")
    ids = [OWNER] + [100 + i for i in range(n_participants - 1)] if n_participants else []
    for uid in ids:
        await repo.get_or_create_user(session, uid, f"U{uid}")
        await repo.add_participant(session, game.id, uid)
    await session.commit()
    return game.id, ids


async def count_assignments(session: AsyncSession, game_id: int) -> int:
    return await session.scalar(
        select(func.count()).select_from(Assignment).where(Assignment.game_id == game_id)
    )


@pytest.mark.parametrize("n", [3, 4, 10, 100])
async def test_draw_game(session: AsyncSession, n: int) -> None:
    game_id, ids = await make_game(session, n)

    assignments = await draw_game(session, game_id, OWNER)
    await session.commit()

    assert len(assignments) == n
    stored = (await session.scalars(select(Assignment).where(Assignment.game_id == game_id))).all()
    assert_single_cycle(ids, {a.santa_id: a.recipient_id for a in stored})

    game = await session.get(Game, game_id, populate_existing=True)
    assert game.status is GameStatus.DRAWN
    assert game.drawn_at is not None


async def test_draw_game_repeat_creates_no_duplicates(session: AsyncSession) -> None:
    game_id, _ = await make_game(session, 5)
    await draw_game(session, game_id, OWNER)
    await session.commit()

    with pytest.raises(AlreadyDrawn):
        await draw_game(session, game_id, OWNER)
    await session.rollback()
    assert await count_assignments(session, game_id) == 5


async def test_draw_game_not_owner(session: AsyncSession) -> None:
    game_id, ids = await make_game(session, 3)
    with pytest.raises(NotOwner):
        await draw_game(session, game_id, ids[1])
    game = await session.get(Game, game_id)
    assert game.status is GameStatus.REGISTRATION
    assert await count_assignments(session, game_id) == 0


@pytest.mark.parametrize("n", [0, 1, 2])
async def test_draw_game_not_enough_participants(session: AsyncSession, n: int) -> None:
    game_id, _ = await make_game(session, n)
    with pytest.raises(NotEnoughParticipants) as exc:
        await draw_game(session, game_id, OWNER)
    assert exc.value.count == n
    game = await session.get(Game, game_id)
    assert game.status is GameStatus.REGISTRATION
    assert game.drawn_at is None
    assert await count_assignments(session, game_id) == 0


async def test_draw_game_finished_game(session: AsyncSession) -> None:
    game_id, _ = await make_game(session, 3)
    game = await session.get(Game, game_id)
    game.status = GameStatus.FINISHED
    await session.commit()
    with pytest.raises(AlreadyDrawn):
        await draw_game(session, game_id, OWNER)


async def test_draw_game_unknown_game(session: AsyncSession) -> None:
    with pytest.raises(GameNotFound):
        await draw_game(session, 404, OWNER)


async def test_draw_game_lost_race(session: AsyncSession) -> None:
    """Параллельный вызов успел закрыть регистрацию между проверкой и записью."""
    game_id, _ = await make_game(session, 3)
    engine = session.bind.sync_engine
    fired = []

    def steal(conn, cursor, statement, parameters, context, executemany):  # noqa: ANN001
        # Имитируем конкурента прямо перед нашим условным UPDATE.
        if not fired and statement.lstrip().upper().startswith("UPDATE GAMES"):
            fired.append(True)
            cursor.execute("UPDATE games SET status = 'drawn' WHERE id = ?", (game_id,))

    event.listen(engine, "before_cursor_execute", steal)
    try:
        with pytest.raises(AlreadyDrawn):
            await draw_game(session, game_id, OWNER)
    finally:
        event.remove(engine, "before_cursor_execute", steal)
    assert fired
    assert await count_assignments(session, game_id) == 0
