from datetime import UTC, datetime

import discord
from discord import app_commands

from citizens.period import parse_period, recent_months
from citizens.ui.stats import citizen_stats_panel
from libs.discord_utils.messages import respond
from libs.interactions import try_accept


async def month_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    months = [(f"{month:%B %Y}", f"{month:%Y-%m}") for month in recent_months(datetime.now(UTC).date())]
    typed = current.strip().casefold()
    return [
        app_commands.Choice(name=name, value=value)
        for name, value in months
        if typed in name.casefold() or typed in value
    ]


@app_commands.describe(
    month="Stats of this month. Leave everything empty for the current month.",
    start="Or a range instead: its first day, like 2026-12-01.",
    end="Last day of the range, like 2026-12-31. Leave empty for today.",
)
@app_commands.autocomplete(month=month_autocomplete)
async def citizen_stats(
    interaction: discord.Interaction,
    month: str | None = None,
    start: str | None = None,
    end: str | None = None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        now = datetime.now(UTC)
        period = parse_period(month, start, end, now.date())
        await respond(interaction, ephemeral=False, **await citizen_stats_panel(period, now))
