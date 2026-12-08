from enum import StrEnum

from aiogram.filters.callback_data import CallbackData


class GameAction(StrEnum):
    PARTICIPANTS = "p"
    CLOSE = "c"
    CLOSE_CONFIRM = "cy"
    CLOSE_CANCEL = "cn"


class GameCallback(CallbackData, prefix="g"):
    action: GameAction
    game_id: int
