from datetime import UTC, datetime, timedelta

import discord
from discord import app_commands

from libs.discord_utils.messages import respond
from libs.interactions import try_accept
from registration.leaderboard import RECRUITING_LEADERBOARD


@app_commands.describe(days="Size of the recent window in days (default 30).")
async def recruiting_leaderboard(
    interaction: discord.Interaction,
    *,
    days: app_commands.Range[int, 1, 3650] = 30,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        start = datetime.now(UTC) - timedelta(days=days)
        message = await RECRUITING_LEADERBOARD.message(start, None, f"in the last {days}d")
        await respond(interaction, ephemeral=False, **message)
