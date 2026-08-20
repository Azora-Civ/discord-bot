from datetime import timedelta, datetime, UTC

import discord_utils

from citizens.models import Citizen
from libs.interactions import try_accept


async def citizen_stats(cog, interaction: discord_utils.Interaction, *, active_days: int) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        citizens = await Citizen.all()

        cutoff = datetime.now(UTC) - timedelta(days=active_days)
        active = [citizen for citizen in citizens if citizen.last_online >= cutoff]

        total = len(citizens)
        total_active = len(active)

        await interaction.edit_original_response(
            content=None,
            embed=citizen_stats_panel(total, total_active, active_days),
        )

def citizen_stats_panel(total: int, active: int, active_days: int):
    inactive = total - active
    embed = discord_utils.Embed(
        title="Citizen Stats",
        color=discord_utils.Color.gold(),
    )
    embed.add_field(name="Citizens", value=str(total), inline=True)
    embed.add_field(name=f"Active ({active_days}d)", value=str(active), inline=True)
    embed.add_field(name="Inactive", value=str(inactive), inline=True)
    return {"embed": embed}