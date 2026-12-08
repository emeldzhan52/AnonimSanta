"""REST API для Mini App."""

from fastapi import APIRouter

from app.api.games import router as games_router
from app.api.health import router as health_router

api_router = APIRouter(prefix="/api")
api_router.include_router(health_router)
api_router.include_router(games_router)
