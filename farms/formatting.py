import time

import discord

from farms.models import FarmState
from libs.discord_utils.formatting import relative_time

STATE_LABELS = {
    FarmState.BEING_FARMED: "⚒️ In Use",
    FarmState.FULLY_GROWN: "✅ Ready",
}


def format_state(state: FarmState, ready_at: int | None) -> str:
    if state == FarmState.GROWING:
        return f"⌛ {relative_time(ready_at)}"
    return STATE_LABELS.get(state, "❓ Unknown")

def format_state_short(state: FarmState, ready_at: int | None) -> str:
    """Only an emoji, or the time left as plain text, which goes stale unless the message is refreshed."""
    if state == FarmState.GROWING:
        return f"`{_short_time_left(ready_at - int(time.time()))}`"
    return STATE_LABELS.get(state, "❓ Unknown").split()[0]


def _short_time_left(seconds: int) -> str:
    """Minutes below an hour (rounded up, so never 0m), else the nearest whole hour."""
    minutes = max(1, -(-seconds // 60))
    if minutes < 60:
        return f"{minutes}m"
    return f"{(minutes + 30) // 60}h"


def state_to_color(state: FarmState) -> discord.Color:
    if state == FarmState.FULLY_GROWN:
        return discord.Color.green()
    if state == FarmState.GROWING:
        return discord.Color.gold()
    return discord.Color.light_grey()
