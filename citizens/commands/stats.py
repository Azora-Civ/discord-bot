import discord

from citizens.ui.panels import citizen_stats_panel
from libs.interactions import try_accept


async def citizen_stats(cog, interaction: discord.Interaction, *, active_days: int) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        total, active = await cog.service.stats(active_days)
        await interaction.edit_original_response(
            content=None,
            embed=citizen_stats_panel(total, active, active_days),
        )
