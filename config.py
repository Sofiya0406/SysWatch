"""Central configuration. Values come from the .env file."""
import os

from dotenv import load_dotenv

load_dotenv()


def _int(name, default):
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return int(default)


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-change-me")

    HOST = os.getenv("HOST", "127.0.0.1")
    PORT = _int("PORT", 5000)

    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = _int("DB_PORT", 3306)
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "root")
    DB_NAME = os.getenv("DB_NAME", "syswatch")

    LIVE_INTERVAL = max(1, _int("LIVE_INTERVAL", 2))
    SAMPLE_INTERVAL = max(2, _int("SAMPLE_INTERVAL", 5))
    PROCESS_SNAPSHOT_EVERY = max(10, _int("PROCESS_SNAPSHOT_EVERY", 60))
    RETENTION_DAYS = max(1, _int("RETENTION_DAYS", 14))
    ALERT_COOLDOWN = max(10, _int("ALERT_COOLDOWN", 300))
