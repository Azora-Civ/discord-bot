import discord_utils

from farms.ui.panels import farm_embed, layered_farm_embed
from farms.queries import farms_for_view
from libs.interactions import try_accept


async def view_farm(cog, interaction: discord_utils.Interaction, *, name: str) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        base_name, layered_farms = await farms_for_view(cog.service, name)
        embed = (
            layered_farm_embed(base_name, layered_farms)
            if len(layered_farms) > 1
            else farm_embed(layered_farms[0][1])
        )
        await interaction.edit_original_response(content=None, embed=embed)
