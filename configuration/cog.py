from typing import TYPE_CHECKING

import discord
from discord import app_commands

import globals
from configuration.panel import ConfigPanel
from libs.interactions import try_accept

if TYPE_CHECKING:
    from main import RoyalSteward


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def config_command(interaction: discord.Interaction) -> None:
    async with try_accept(interaction, defer=False) as should_process:
        if should_process:
            await interaction.response.send_message(view=ConfigPanel(), ephemeral=True)


async def setup(bot: "RoyalSteward") -> None:
    bot.tree.add_command(
        app_commands.Command(
            name="config",
            description="[ADMIN] Configure roles, channels and other bot settings.",
            callback=config_command,
        ),
        guild=globals.guild,
    )
