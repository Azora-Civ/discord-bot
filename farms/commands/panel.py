import discord_utils

import config as cfg
from farms.ui.panels import panel_embed
from libs.exceptions import BadRequestException
from libs.interactions import try_accept


async def post_panel(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction, ephemeral=True) as should_process:
        if not should_process:
            return

        if interaction.channel is None:
            raise BadRequestException("This command must be used in a channel.")

        message = await interaction.channel.send(embed=await panel_embed(cog.bot))
        await cog.bot.db.key_values.set_int(cfg.FARMS_PANEL_CHANNEL_ID_KEY, message.channel.id)
        await cog.bot.db.key_values.set_int(cfg.FARMS_PANEL_MESSAGE_ID_KEY, message.id)

        await interaction.edit_original_response(content="Farm panel posted.")
