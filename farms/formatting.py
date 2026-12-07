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

def state_to_color(state: FarmState) -> discord.Color:
    if state == FarmState.FULLY_GROWN:
        return discord.Color.green()
    if state == FarmState.GROWING:
        return discord.Color.gold()
    return discord.Color.light_grey()
