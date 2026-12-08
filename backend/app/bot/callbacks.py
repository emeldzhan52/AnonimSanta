from enum import StrEnum
from typing import Annotated

from aiogram.filters.callback_data import CallbackData
from pydantic import Field

# ID игры из callback_data может быть подделан: ограничиваем диапазоном INTEGER в БД.
GameId = Annotated[int, Field(ge=0, le=2**31 - 1)]


class GameAction(StrEnum):
    PARTICIPANTS = "p"
    CLOSE = "c"
    CLOSE_CONFIRM = "cy"
    CLOSE_CANCEL = "cn"


class GameCallback(CallbackData, prefix="g"):
    action: GameAction
    game_id: GameId


class ChatTarget(StrEnum):
    RECIPIENT = "r"  # написать подопечному (я — Санта)
    SANTA = "s"  # написать Санте (я — подопечный)


class ChatCallback(CallbackData, prefix="m"):
    target: ChatTarget
    # 0 — игра не выбрана: спросить, в какой.
    game_id: GameId = 0
