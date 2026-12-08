from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot import texts
from app.bot.callbacks import GameAction, GameCallback
from app.db.models import Game


def _btn(text: str, action: GameAction, game_id: int) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=text, callback_data=GameCallback(action=action, game_id=game_id).pack()
    )


def manage_game(game_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [_btn(texts.BTN_PARTICIPANTS, GameAction.PARTICIPANTS, game_id)],
            [_btn(texts.BTN_CLOSE, GameAction.CLOSE, game_id)],
        ]
    )


def confirm_close(game_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                _btn(texts.BTN_CONFIRM_CLOSE, GameAction.CLOSE_CONFIRM, game_id),
                _btn(texts.BTN_CANCEL_CLOSE, GameAction.CLOSE_CANCEL, game_id),
            ]
        ]
    )


def my_games(owned_open_games: list[Game]) -> InlineKeyboardMarkup | None:
    if not owned_open_games:
        return None
    builder = InlineKeyboardBuilder()
    for game in owned_open_games:
        short = game.title if len(game.title) <= 20 else game.title[:19] + "…"
        builder.row(
            _btn(f"👥 {short}", GameAction.PARTICIPANTS, game.id),
            _btn("🔒 Закрыть", GameAction.CLOSE, game.id),
        )
    return builder.as_markup()


def webapp_url(base_url: str, game_id: int) -> str:
    sep = "&" if "?" in base_url else "?"
    return f"{base_url}{sep}game={game_id}"


def spin_wheel(base_url: str, game_id: int) -> InlineKeyboardMarkup | None:
    """Кнопка Mini App. Telegram принимает только HTTPS — иначе кнопки нет."""
    if not base_url.startswith("https://"):
        return None
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=texts.BTN_SPIN, web_app=WebAppInfo(url=webapp_url(base_url, game_id)))]
        ]
    )
