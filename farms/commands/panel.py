import discord
from discord import app_commands

import config as cfg
from farms.ui.all_farms_panel import all_farms_panel
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.key_value import KeyValue


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def post_panel(interaction: discord.Interaction) -> None:
    async with try_accept(interaction, ephemeral=True) as should_process:
        if not should_process:
            return

        if interaction.channel is None:
            raise BadRequestException("This command must be used in a channel.")

        message = await interaction.channel.send(**await all_farms_panel())

        await KeyValue.set_int(cfg.FARMS_PANEL_CHANNEL_ID_KEY, message.channel.id)
        await KeyValue.set_int(cfg.FARMS_PANEL_MESSAGE_ID_KEY, message.id)

        await respond(
            interaction,

            content="Farm panel posted."
        )
