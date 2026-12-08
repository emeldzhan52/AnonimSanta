"""Тексты бота (на русском). Пользовательские данные экранируются: parse_mode = HTML."""

from html import escape

from app.db.models import GameStatus

INTERNAL_ERROR = "Ой, что-то пошло не так 😔 Попробуй ещё раз чуть позже."

# --- /start ---

START = (
    "Привет! 🎅\n\n"
    "Я помогу провести «Тайного Санту» 🎁\n"
    "🎄 /new — создать игру и пригласить друзей\n"
    "📋 /my — мои игры\n"
    "✉️ /write — написать подопечному, /reply — ответить Санте"
)

# --- /new ---

ASK_TITLE = "Как назовём игру? ✨\nНапример: <i>Новый год в офисе 🎄</i>\n\nПередумал — /cancel"
TITLE_INVALID = "Название должно быть от 1 до {max} символов. Попробуй ещё раз ✍️"
TITLE_NOT_COMMAND = "Это похоже на команду 🙂 Напиши название игры или /cancel"
TITLE_NOT_TEXT = "Пришли название текстом, пожалуйста ✍️"
CANCELLED = "Окей, отменил ❄️"
NOTHING_TO_CANCEL = "Нечего отменять 🙂"


def game_created(title: str, invite_link: str) -> str:
    return (
        f"🎉 Игра «{escape(title)}» создана! Ты уже в ней как организатор.\n\n"
        "Отправь друзьям ссылку-приглашение 👇\n"
        f"{escape(invite_link)}\n\n"
        "Когда все соберутся, закрой регистрацию — и я проведу жеребьёвку 🎡"
    )


# --- вступление ---


def joined(title: str) -> str:
    return f"Ты в игре „{escape(title)}“! Жди жеребьёвку 🎄"


def already_joined(title: str) -> str:
    return f"Ты уже в игре „{escape(title)}“ 😊 Жди жеребьёвку 🎄"


def registration_closed(title: str) -> str:
    return f"Регистрация в игре „{escape(title)}“ уже закрыта 🔒\nСпроси организатора про следующую игру!"


GAME_NOT_FOUND = "Хм, такой игры не нашлось 🤔 Проверь ссылку у организатора."


def owner_new_participant(name: str, title: str, count: int) -> str:
    return f"🦌 {escape(name)} присоединяется к игре „{escape(title)}“! Участников: {count}"


# --- /my ---

STATUS_LABELS = {
    GameStatus.REGISTRATION: "📝 идёт регистрация",
    GameStatus.DRAWN: "🎡 жеребьёвка проведена",
    GameStatus.FINISHED: "🏁 завершена",
}

NO_GAMES = "У тебя пока нет игр ☃️\nСоздай свою: /new"
MY_GAMES_HEADER = "🎄 <b>Твои игры</b>\n"


def my_game_line(title: str, status: GameStatus, count: int, is_owner: bool) -> str:
    owner = " · 👑 ты организатор" if is_owner else ""
    return f"• „{escape(title)}“ — {STATUS_LABELS[status]}, участников: {count}{owner}"


MY_GAMES_MANAGE_HINT = "\nКнопки «👥» и «🔒» — для игр, где ты организатор 👇"
MY_GAMES_CHAT_HINT = "✉️ Анонимно написать подопечному или Санте — кнопками ниже."

# --- участники ---


def participants_list(title: str, names: list[str]) -> str:
    lines = "\n".join(f"{i}. {escape(name)}" for i, name in enumerate(names, 1))
    return f"👥 <b>Участники „{escape(title)}“</b> ({len(names)}):\n{lines}"


ONLY_OWNER = "Это может только организатор игры 👑"
GAME_GONE = "Игра не найдена 🤔"

# --- закрытие регистрации ---


def confirm_close(title: str, count: int) -> str:
    return (
        f"Точно закрыть регистрацию в „{escape(title)}“? 🔒\n"
        f"Участников: {count}. После этого вступить будет нельзя, "
        "а я сразу распределю, кто кому дарит подарок."
    )


def not_enough_participants(count: int, required: int) -> str:
    return f"Пока участников {count}, а нужно минимум {required} 🙈 Позови ещё друзей!"


ALREADY_DRAWN = "Жеребьёвка в этой игре уже проведена 🎡"
CLOSE_CANCELLED = "Окей, регистрация продолжается 🎄"


def drawn_broadcasting(title: str, count: int) -> str:
    return f"🔒 Регистрация в „{escape(title)}“ закрыта, пары распределены! Рассылаю приглашения {count} участникам… ✉️"


def draw_ready(title: str) -> str:
    return f"🎄 Игра „{escape(title)}“: жеребьёвка готова! Крути колесо 🎡"


DRAW_READY_NO_WEBAPP = "\n\n<i>Кнопка колеса появится, когда у Mini App будет HTTPS-адрес.</i>"


def broadcast_report(sent: int, total: int, failed_names: list[str]) -> str:
    text = f"✅ Готово! Сообщение получили {sent} из {total} участников."
    if failed_names:
        names = ", ".join(escape(n) for n in failed_names)
        text += (
            f"\n⚠️ Не удалось написать: {names}. Скорее всего, они не запускали бота или "
            "заблокировали его — попроси их открыть бота и нажать /my."
        )
    return text


# --- кнопки ---

BTN_PARTICIPANTS = "👥 Участники"
BTN_CLOSE = "🔒 Закрыть регистрацию"
BTN_CONFIRM_CLOSE = "✅ Да, распределить"
BTN_CANCEL_CLOSE = "↩️ Отмена"
BTN_SPIN = "🎡 Крутить колесо"


# --- анонимный чат ---

BTN_WRITE_RECIPIENT = "✉️ Написать подопечному"
BTN_WRITE_SANTA = "✉️ Ответить Санте"
BTN_REPLY = "↩️ Ответить"

FROM_SANTA = "🎅 Твой Тайный Санта пишет:"
FROM_RECIPIENT = "🎁 Ответ от подопечного:"


def ask_message_to_recipient(title: str) -> str:
    return (
        f"✍️ Напиши сообщение подопечному из игры „{escape(title)}“.\n"
        "Можно текст, фото или стикер. Я передам его анонимно 🤫\n\nПередумал — /cancel"
    )


def ask_message_to_santa(title: str) -> str:
    return (
        f"✍️ Напиши сообщение своему Тайному Санте из игры „{escape(title)}“.\n"
        "Можно текст, фото или стикер. Санта не узнает ничего, кроме самого сообщения 🎁\n\nПередумал — /cancel"
    )


CHOOSE_GAME = "В какой игре? 🎄"
NO_CHAT_GAMES = "Переписка откроется после жеребьёвки 🎡 Загляни в /my."
CHAT_GAME_UNAVAILABLE = "Эта игра недоступна для переписки 🤔"
MESSAGE_SENT = "✅ Отправлено! Если придёт ответ, я сразу перешлю."
MESSAGE_NOT_DELIVERED = "😔 Не получилось доставить: похоже, адресат заблокировал бота. Попробуй позже."
UNSUPPORTED_CONTENT = "Пока можно отправить только текст, фото или стикер 🙂"
CHAT_COMMAND_HINT = "Это похоже на команду 🙂 Напиши сообщение или /cancel"
PHOTO_FALLBACK = "[фото]"
STICKER_FALLBACK = "[стикер]"


def message_too_long(limit: int) -> str:
    return f"Слишком длинно 🙈 Уложись в {limit} символов."


def rate_limited(seconds: float) -> str:
    return f"Не так быстро ❄️ Следующее сообщение можно через {max(1, round(seconds))} с."


def incoming(header: str, body: str) -> str:
    return f"{header}\n\n{escape(body)}" if body else header


def chat_short_title(title: str) -> str:
    return title if len(title) <= 14 else title[:13] + "…"
