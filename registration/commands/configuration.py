import discord_utils
from discord_utils import app_commands

import config as cfg
from libs.interactions import try_accept
from libs.orm_models import KeyValue
from registration.snitch import cache_snitch_config
from registration.ui.modals.duchy import registration_duchy_modal
from registration.ui.modals.embed import RegistrationEmbedModal
from registration.ui.panels.registration import get_embed_config, registration_panel


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def edit_panel(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction, defer=False, ephemeral=False) as should_process:
        if not should_process:
            return

        embed_config = await get_embed_config()
        await interaction.response.send_modal(RegistrationEmbedModal(embed_config))


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def post_panel(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        panel = await registration_panel()
        await interaction.channel.send(**panel)
        await interaction.edit_original_response(content="Registration panel posted.")


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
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

        await KeyValue.update_or_create(defaults={"value": snitch}, key=cfg.REGISTRATION_SNITCH_NAME_KEY)
        await KeyValue.update_or_create(defaults={"value": snitch_group}, key=cfg.REGISTRATION_SNITCH_GROUP_KEY)
        await KeyValue.update_or_create(defaults={"value": str(channel.id)}, key=cfg.REGISTRATION_SNITCH_CHANNEL_ID_KEY)
        await cache_snitch_config(cog)
        await interaction.edit_original_response(
            content=(
                "Successfully updated the registration snitch. Will now listen to snitch hits "
                f"of '{snitch}' on '{snitch_group}' in {channel.mention}."
            )
        )


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def set_duchies(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction, defer=False, ephemeral=False) as should_process:
        if not should_process:
            return

        await interaction.response.send_modal(await registration_duchy_modal())
