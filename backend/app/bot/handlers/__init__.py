from aiogram import Router

from app.bot.handlers import manage, my_games, new_game, start


def build_router() -> Router:
    """Новый корневой роутер на каждый диспетчер (роутер нельзя подключить дважды)."""
    router = Router(name="root")
    # Порядок важен: команды раньше, чем ввод названия в FSM.
    router.include_routers(
        start.build_router(),
        my_games.build_router(),
        manage.build_router(),
        new_game.build_router(),
    )
    return router
