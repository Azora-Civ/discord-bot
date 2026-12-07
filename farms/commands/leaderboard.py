import time

import discord
from discord import app_commands

from farms.stats import ranked_completions
from farms.ui.leaderboard_panel import farm_leaderboard_panel
from libs.discord_utils.messages import respond
from libs.interactions import try_accept

SECONDS_PER_DAY = 86_400


@app_commands.describe(days="Size of the recent window in days (default 30).")
async def farm_leaderboard(
    interaction: discord.Interaction,
    *,
    days: app_commands.Range[int, 1, 3650] = 30,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        rows = await ranked_completions(int(time.time()) - days * SECONDS_PER_DAY)

        await respond(
            interaction,
            ephemeral=False,
            **farm_leaderboard_panel(rows, f"in the last {days}d"),
        )
