"""Авторизация Mini App по initData Telegram.

Клиент шлёт «Authorization: tma <initData>». Подпись проверяется по алгоритму
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app:
secret_key = HMAC_SHA256(key="WebAppData", msg=BOT_TOKEN),
hash = hex(HMAC_SHA256(key=secret_key, msg=data_check_string)),
где data_check_string — все поля, кроме hash, отсортированные и склеенные «key=value» через \\n.
"""

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Annotated
from urllib.parse import parse_qsl

from fastapi import Depends, Header, HTTPException, status

from app.api.deps import SessionDep, SettingsDep
from app.db.models import User
from app.services import repo

# Допуск на расхождение часов клиента и сервера.
_CLOCK_SKEW_SECONDS = 60


class InitDataError(ValueError):
    pass


@dataclass(frozen=True)
class TelegramUser:
    id: int
    first_name: str
    username: str | None


def validate_init_data(
    init_data: str, bot_token: str, max_age_seconds: int, now: float | None = None
) -> TelegramUser:
    """Проверяет подпись и срок initData, возвращает пользователя. Иначе InitDataError."""
    if not bot_token:
        raise InitDataError("BOT_TOKEN не задан")
    try:
        fields = dict(parse_qsl(init_data, keep_blank_values=True, strict_parsing=True))
    except ValueError as e:
        raise InitDataError("initData не разбирается") from e

    received_hash = fields.pop("hash", None)
    if not received_hash:
        raise InitDataError("Нет hash")
    data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret_key = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected_hash, received_hash):
        raise InitDataError("Неверная подпись")

    try:
        auth_date = int(fields["auth_date"])
    except (KeyError, ValueError) as e:
        raise InitDataError("Нет auth_date") from e
    now = time.time() if now is None else now
    if now - auth_date > max_age_seconds:
        raise InitDataError("initData устарела")
    if auth_date - now > _CLOCK_SKEW_SECONDS:
        raise InitDataError("auth_date из будущего")

    try:
        raw_user = json.loads(fields["user"])
        return TelegramUser(
            id=int(raw_user["id"]),
            first_name=str(raw_user.get("first_name") or ""),
            username=raw_user.get("username"),
        )
    except (KeyError, ValueError, TypeError) as e:
        raise InitDataError("Нет данных пользователя") from e


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail)


async def get_current_user(
    session: SessionDep,
    settings: SettingsDep,
    authorization: Annotated[str | None, Header()] = None,
) -> User:
    """Зависимость: пользователь из заголовка Authorization (создаётся в БД при первом входе)."""
    if not authorization:
        raise _unauthorized("Нужен заголовок Authorization")
    scheme, _, credentials = authorization.partition(" ")
    scheme = scheme.lower()
    credentials = credentials.strip()

    if scheme == "tma":
        try:
            tg = validate_init_data(credentials, settings.bot_token, settings.init_data_max_age_seconds)
        except InitDataError as e:
            raise _unauthorized(f"Неверный initData: {e}") from e
        user = await repo.get_or_create_user(session, tg.id, tg.first_name, tg.username)
    elif scheme == "debug" and settings.debug:
        try:
            user_id = int(credentials)
        except ValueError as e:
            raise _unauthorized("debug: нужен числовой user_id") from e
        user = await repo.get_user(session, user_id) or await repo.get_or_create_user(
            session, user_id, f"Тестовый {user_id}"
        )
    else:
        raise _unauthorized("Поддерживается только «tma <initData>»")

    await session.commit()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
