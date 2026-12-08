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


class ChatTarget(StrEnum):
    RECIPIENT = "r"  # написать подопечному (я — Санта)
    SANTA = "s"  # написать Санте (я — подопечный)


class ChatCallback(CallbackData, prefix="m"):
    target: ChatTarget
    # 0 — игра не выбрана: спросить, в какой.
    game_id: int = 0
