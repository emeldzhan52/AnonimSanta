from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot import texts
from app.bot.callbacks import ChatCallback, ChatTarget, GameAction, GameCallback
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


def _chat_btn(text: str, target: ChatTarget, game_id: int) -> InlineKeyboardButton:
    return InlineKeyboardButton(
        text=text, callback_data=ChatCallback(target=target, game_id=game_id).pack()
    )


def chat_buttons(game_id: int) -> list[list[InlineKeyboardButton]]:
    return [
        [_chat_btn(texts.BTN_WRITE_RECIPIENT, ChatTarget.RECIPIENT, game_id)],
        [_chat_btn(texts.BTN_WRITE_SANTA, ChatTarget.SANTA, game_id)],
    ]


def chat_reply(target: ChatTarget, game_id: int) -> InlineKeyboardMarkup:
    """Кнопка «Ответить» под входящим анонимным сообщением."""
    return InlineKeyboardMarkup(inline_keyboard=[[_chat_btn(texts.BTN_REPLY, target, game_id)]])


def choose_chat_game(target: ChatTarget, games: list[tuple[int, str]]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for game_id, title in games:
        builder.row(_chat_btn(f"🎄 {title}", target, game_id))
    return builder.as_markup()


def my_games(owned_open_games: list[Game], chat_games: list[Game] | None = None) -> InlineKeyboardMarkup | None:
    chat_games = chat_games or []
    if not owned_open_games and not chat_games:
        return None
    builder = InlineKeyboardBuilder()
    for game in chat_games:
        short = texts.chat_short_title(game.title)
        builder.row(
            _chat_btn(f"✉️ Подопечному · {short}", ChatTarget.RECIPIENT, game.id),
            _chat_btn(f"✉️ Санте · {short}", ChatTarget.SANTA, game.id),
        )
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


def has_webapp(base_url: str) -> bool:
    """Telegram принимает кнопки Mini App только с HTTPS."""
    return base_url.startswith("https://")


def draw_ready(base_url: str, game_id: int) -> InlineKeyboardMarkup:
    """Кнопка Mini App (если есть HTTPS-адрес) и кнопки анонимной переписки."""
    rows: list[list[InlineKeyboardButton]] = []
    if has_webapp(base_url):
        rows.append(
            [InlineKeyboardButton(text=texts.BTN_SPIN, web_app=WebAppInfo(url=webapp_url(base_url, game_id)))]
        )
    rows.extend(chat_buttons(game_id))
    return InlineKeyboardMarkup(inline_keyboard=rows)
