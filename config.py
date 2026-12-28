import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if value is None or not value.strip():
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _env_int(name: str, default: int | None = None, *, minimum: int | None = None) -> int:
    raw_value = os.getenv(name)
    if raw_value is None or not raw_value.strip():
        if default is None:
            raise RuntimeError(f"Missing required environment variable: {name}")
        value = default
    else:
        try:
            value = int(raw_value)
        except ValueError as exc:
            raise RuntimeError(f"Environment variable {name} must be an integer.") from exc

    if minimum is not None and value < minimum:
        raise RuntimeError(f"Environment variable {name} must be at least {minimum}.")

    return value


# Bootstrap only. Everything else (roles, channels, tags, thresholds) is a runtime setting edited with /config;
# see the settings.py module of each feature. Their old env vars are copied into the database on first start.

# General
TOKEN = _required_env("DISCORD_TOKEN")
GUILD_ID = _env_int("GUILD_ID")


# DB
DB_PATH = os.getenv("DB_PATH") or "azora.db"


# Creative server link. Off without a token; the plugin's .env needs the same one as BOT_TOKEN.
CREATIVE_LINK_TOKEN = (os.getenv("CREATIVE_LINK_TOKEN") or "").strip()
CREATIVE_LINK_HOST = os.getenv("CREATIVE_LINK_HOST") or "127.0.0.1"
CREATIVE_LINK_PORT = _env_int("CREATIVE_LINK_PORT", 8765, minimum=1)


# Macros API. Off without a token: a fine-grained GitHub token that can only read the contents of the macros repo.
MACROS_GITHUB_TOKEN = (os.getenv("MACROS_GITHUB_TOKEN") or "").strip()
MACROS_API_HOST = os.getenv("MACROS_API_HOST") or "127.0.0.1"
MACROS_API_PORT = _env_int("MACROS_API_PORT", 8095, minimum=1)


# Logging
LOG_FILE = os.getenv("LOG_FILE") or "bot.log"
LOG_PATH = Path(os.getenv("LOG_PATH") or "logs")


# Internal state stored in key_values (not user settings)
REGISTRATION_EMBED_KEY = "registration.embed"
REGISTRATION_DUCHY_KEY = "registration.duchy"
MACROS_ANNOUNCED_KEY = "macros.announced_versions"
FARMS_PANEL_CHANNEL_ID_KEY = "farms.panel_channel_id"
FARMS_PANEL_MESSAGE_ID_KEY = "farms.panel_message_id"
FARMS_LEADERBOARD_LAST_MONTH_KEY = "farms.leaderboard_last_month"
FARMS_LIVE_LEADERBOARD_CHANNEL_ID_KEY = "farms.live_leaderboard_channel_id"
FARMS_LIVE_LEADERBOARD_MESSAGE_ID_KEY = "farms.live_leaderboard_message_id"
RECRUITING_LEADERBOARD_LAST_MONTH_KEY = "registration.recruiting_leaderboard_last_month"
RECRUITING_LIVE_LEADERBOARD_CHANNEL_ID_KEY = "registration.live_recruiting_leaderboard_channel_id"
RECRUITING_LIVE_LEADERBOARD_MESSAGE_ID_KEY = "registration.live_recruiting_leaderboard_message_id"
