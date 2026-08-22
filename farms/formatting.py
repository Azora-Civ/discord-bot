import discord

from libs.discord_utils.formatting import relative_time
from farms.models import FarmState


def format_state(state, ready_at) -> str | None:
    if state == FarmState.UNKNOWN:
        return "❓ Unknown"
    elif state == FarmState.GROWING:
        return f"⌛ {relative_time(ready_at)}"
    elif state == FarmState.BEING_FARMED:
        return "⚒️ In Use"
    if state == FarmState.FULLY_GROWN:
        return "✅ Ready"

    return "❓ Unknown"

def state_to_color(state: FarmState) -> discord.Color:
    if state == FarmState.FULLY_GROWN:
        return discord.Color.green()
    if state == FarmState.GROWING:
        return discord.Color.gold()
    return discord.Color.light_grey()
