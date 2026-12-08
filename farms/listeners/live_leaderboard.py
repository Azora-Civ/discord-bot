"""A single message showing this month's leaderboard, edited after each finished farm and reset each month."""

from datetime import UTC, datetime

import discord

import config as cfg
from farms.listeners.monthly_leaderboard import month_key
from farms.stats import ranked_completions
from farms.ui.leaderboard_panel import farm_leaderboard_panel
from libs.discord_utils.messages import get_message
from libs.key_value import KeyValue

KEYS = (cfg.FARMS_LIVE_LEADERBOARD_CHANNEL_ID_KEY, cfg.FARMS_LIVE_LEADERBOARD_MESSAGE_ID_KEY)

_shown_month: str | None = None


async def live_leaderboard_panel(now: datetime | None = None) -> dict[str, object]:
    now = now or datetime.now(UTC)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    month_name = start.strftime("%B %Y")

    rows = await ranked_completions(int(start.timestamp()))
    message = farm_leaderboard_panel(rows, f"so far in {month_name}", title=f"Farm Leaderboard — {month_name}")
    embed: discord.Embed = message["embed"]
    embed.timestamp = now  # shown as "Today at …" next to the footer
    return message


async def refresh_live_leaderboard() -> None:
    global _shown_month

    channel_id = await KeyValue.get_int(cfg.FARMS_LIVE_LEADERBOARD_CHANNEL_ID_KEY)
    message_id = await KeyValue.get_int(cfg.FARMS_LIVE_LEADERBOARD_MESSAGE_ID_KEY)
    if channel_id is None or message_id is None:
        return

    message = await get_message(channel_id, message_id)
    if message is None:
        await KeyValue.filter(key__in=KEYS).delete()
        return

    now = datetime.now(UTC)
    await message.edit(**await live_leaderboard_panel(now))
    _shown_month = month_key(now)


async def refresh_live_leaderboard_if_month_changed() -> None:
    """Resets the message when a new month starts; also brings it up to date once after startup."""
    if _shown_month != month_key():
        await refresh_live_leaderboard()
