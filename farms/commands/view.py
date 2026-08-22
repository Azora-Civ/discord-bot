import discord
from discord import app_commands

from farms.autocomplete import farm_autocomplete
from farms.ui.farm_panel import farm_panel
from libs.discord_utils.messages import respond
from libs.interactions import try_accept


@app_commands.describe(name="Farm name.")
@app_commands.autocomplete(name=farm_autocomplete)
async def view_farm(interaction: discord.Interaction, *, name: str) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        await respond(
            interaction,
            ephemeral=False,

            **await farm_panel(name)
        )
