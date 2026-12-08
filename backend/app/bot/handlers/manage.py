"""Кнопки организатора: «Участники» и «Закрыть регистрацию»."""

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import keyboards, texts
from app.bot.broadcast import broadcast
from app.bot.callbacks import GameAction, GameCallback
from app.config import Settings
from app.db.models import User
from app.services.draw import (
    AlreadyDrawn,
    DrawError,
    GameNotFound,
    NotEnoughParticipants,
    NotOwner,
)
from app.services.games import check_can_close, close_registration, list_participants_for_owner


def _error_text(error: DrawError) -> str:
    match error:
        case NotOwner():
            return texts.ONLY_OWNER
        case GameNotFound():
            return texts.GAME_GONE
        case AlreadyDrawn():
            return texts.ALREADY_DRAWN
        case NotEnoughParticipants(count=count, required=required):
            return texts.not_enough_participants(count, required)
    return texts.GAME_GONE


def _display_name(first_name: str, username: str | None) -> str:
    return f"{first_name} (@{username})" if username else first_name


async def show_participants(
    callback: CallbackQuery, callback_data: GameCallback, session: AsyncSession, db_user: User, bot: Bot
) -> None:
    try:
        game, participants = await list_participants_for_owner(session, callback_data.game_id, db_user.id)
    except DrawError as e:
        await callback.answer(_error_text(e), show_alert=True)
        return
    names = [_display_name(p.user.first_name, p.user.username) for p in participants]
    # Пишем в личку по ID: исходное сообщение с кнопкой могло стать недоступным (старше 48 ч).
    await bot.send_message(callback.from_user.id, texts.participants_list(game.title, names))
    await callback.answer()


async def ask_close(
    callback: CallbackQuery, callback_data: GameCallback, session: AsyncSession, db_user: User, bot: Bot
) -> None:
    try:
        game, count = await check_can_close(session, callback_data.game_id, db_user.id)
    except DrawError as e:
        await callback.answer(_error_text(e), show_alert=True)
        return
    await bot.send_message(
        callback.from_user.id,
        texts.confirm_close(game.title, count),
        reply_markup=keyboards.confirm_close(game.id),
    )
    await callback.answer()


async def cancel_close(callback: CallbackQuery) -> None:
    if isinstance(callback.message, Message):
        await callback.message.edit_text(texts.CLOSE_CANCELLED)
    await callback.answer()


async def confirm_close(
    callback: CallbackQuery,
    callback_data: GameCallback,
    session: AsyncSession,
    db_user: User,
    bot: Bot,
    settings: Settings,
) -> None:
    try:
        game, participants = await close_registration(session, callback_data.game_id, db_user.id)
    except DrawError as e:
        await callback.answer(_error_text(e), show_alert=True)
        return
    # Жеребьёвка фиксируется до рассылки: даже если рассылка оборвётся, пары сохранены.
    await session.commit()
    await callback.answer()
    if isinstance(callback.message, Message):
        await callback.message.edit_text(texts.drawn_broadcasting(game.title, len(participants)))

    markup = keyboards.draw_ready(settings.webapp_url, game.id)
    text = texts.draw_ready(game.title)
    if not keyboards.has_webapp(settings.webapp_url):
        text += texts.DRAW_READY_NO_WEBAPP
    result = await broadcast(
        bot,
        [p.user_id for p in participants],
        text,
        reply_markup=markup,
        delay=settings.broadcast_delay,
    )
    names = {p.user_id: p.user.first_name for p in participants}
    await bot.send_message(
        db_user.id,
        texts.broadcast_report(len(result.sent), len(participants), [names[i] for i in result.failed]),
    )


def build_router() -> Router:
    router = Router(name="manage")
    router.callback_query.register(
        show_participants, GameCallback.filter(F.action == GameAction.PARTICIPANTS)
    )
    router.callback_query.register(ask_close, GameCallback.filter(F.action == GameAction.CLOSE))
    router.callback_query.register(cancel_close, GameCallback.filter(F.action == GameAction.CLOSE_CANCEL))
    router.callback_query.register(confirm_close, GameCallback.filter(F.action == GameAction.CLOSE_CONFIRM))
    return router
