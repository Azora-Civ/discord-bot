import discord_utils

import config as cfg
from libs.interactions import try_accept
from registration.ui.modals.duchy import registration_duchy_modal
from registration.ui.modals.embed import RegistrationEmbedModal
from registration.ui.panels.registration import get_embed_config, registration_panel


async def edit_panel(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction, defer=False, ephemeral=False) as should_process:
        if not should_process:
            return

        embed_config = await get_embed_config(cog.bot.db)
        await interaction.response.send_modal(RegistrationEmbedModal(cog.bot.db, embed_config))


async def post_panel(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        panel = await registration_panel(cog.bot.db)
        await interaction.channel.send(**panel)
        await interaction.edit_original_response(content="Registration panel posted.")


async def set_registration_snitch(
    cog,
    interaction: discord_utils.Interaction,
    *,
    snitch: str,
    snitch_group: str,
    channel: discord_utils.TextChannel,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        await cog.key_values.set(key=cfg.REGISTRATION_SNITCH_NAME_KEY, value=snitch)
        await cog.key_values.set(key=cfg.REGISTRATION_SNITCH_GROUP_KEY, value=snitch_group)
        await cog.key_values.set_int(key=cfg.REGISTRATION_SNITCH_CHANNEL_ID_KEY, value=channel.id)
        await cog._set_snitch_regex()
        await interaction.edit_original_response(
            content=(
                "Successfully updated the registration snitch. Will now listen to snitch hits "
                f"of '{snitch}' on '{snitch_group}' in {channel.mention}."
            )
        )


async def set_duchies(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction, defer=False, ephemeral=False) as should_process:
        if not should_process:
            return

        await interaction.response.send_modal(await registration_duchy_modal(cog.bot.db))
