import os

# Тесты не должны ходить в Telegram и трогать рабочую БД.
os.environ.setdefault("BOT_TOKEN", "")
os.environ["RUN_BOT"] = "false"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///:memory:"
