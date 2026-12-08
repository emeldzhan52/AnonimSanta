"""Эндпоинты Mini App: /api/games/{id}, /wheel, /spin, /recipient."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, status
from pydantic import BaseModel

from app.api.auth import CurrentUser
from app.api.deps import SessionDep, SettingsDep
from app.db.models import GameStatus
from app.services import miniapp
from app.services.draw import GameNotFound

router = APIRouter(prefix="/games", tags=["games"])

# Подделанный ?game= не должен ронять запрос: только положительные INTEGER.
GameId = Annotated[int, Path(gt=0, le=2**31 - 1)]


class GameOut(BaseModel):
    id: int
    title: str
    status: GameStatus
    is_owner: bool
    participants_count: int
    spun: bool
    # Username бота — для кнопки «Написать подопечному» (ссылка t.me/<бот>?start=write_<id>).
    bot_username: str | None = None


class WheelOut(BaseModel):
    names: list[str]


class RecipientOut(BaseModel):
    recipient_name: str
    target_index: int
    spun_at: datetime


ERRORS = {
    GameNotFound: (status.HTTP_404_NOT_FOUND, "Игра не найдена"),
    miniapp.NotParticipant: (status.HTTP_403_FORBIDDEN, "Ты не участвуешь в этой игре"),
    miniapp.NotDrawn: (status.HTTP_409_CONFLICT, "Жеребьёвка ещё не проведена"),
    miniapp.NotSpun: (status.HTTP_409_CONFLICT, "Колесо ещё не крутили"),
}


def _http_error(error: Exception) -> HTTPException:
    code, detail = ERRORS[type(error)]
    return HTTPException(code, detail=detail)


_handled = tuple(ERRORS)


@router.get("/{game_id}")
async def get_game(game_id: GameId, session: SessionDep, settings: SettingsDep, user: CurrentUser) -> GameOut:
    try:
        view = await miniapp.get_game_view(session, game_id, user.id)
    except _handled as e:
        raise _http_error(e) from e
    return GameOut(**view.__dict__, bot_username=settings.bot_username.lstrip("@") or None)


@router.get("/{game_id}/wheel")
async def get_wheel(game_id: GameId, session: SessionDep, user: CurrentUser) -> WheelOut:
    try:
        names = await miniapp.get_wheel(session, game_id, user.id)
    except _handled as e:
        raise _http_error(e) from e
    return WheelOut(names=names)


@router.post("/{game_id}/spin")
async def spin(game_id: GameId, session: SessionDep, user: CurrentUser) -> RecipientOut:
    try:
        result = await miniapp.spin(session, game_id, user.id)
    except _handled as e:
        raise _http_error(e) from e
    await session.commit()
    return RecipientOut(**result.__dict__)


@router.get("/{game_id}/recipient")
async def get_recipient(game_id: GameId, session: SessionDep, user: CurrentUser) -> RecipientOut:
    try:
        result = await miniapp.get_recipient(session, game_id, user.id)
    except _handled as e:
        raise _http_error(e) from e
    return RecipientOut(**result.__dict__)
