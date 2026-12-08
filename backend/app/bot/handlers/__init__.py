from aiogram import Router

from app.bot.handlers import chat, manage, my_games, new_game, start


def build_router() -> Router:
    """Новый корневой роутер на каждый диспетчер (роутер нельзя подключить дважды)."""
    router = Router(name="root")
    # Порядок важен: команды раньше, чем ввод названия в FSM.
    router.include_routers(
        start.build_router(),
        my_games.build_router(),
        manage.build_router(),
        chat.build_router(),
        new_game.build_router(),  # здесь же /cancel — до ввода сообщений
        chat.build_input_router(),
    )
    return router
