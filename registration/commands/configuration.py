import discord
from discord import app_commands

import config as cfg
from libs.discord_utils.messages import respond
from libs.key_value import KeyValue
from libs.interactions import try_accept
from registration.listeners.snitch_hit import cache_snitch_config
from registration.ui.set_duchy_modal import set_duchy_modal
from registration.ui.edit_registration_embed_modal import RegistrationEmbedModal
from registration.ui.registrator_panel import get_embed_config, registration_panel


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def edit_panel(interaction: discord.Interaction) -> None:
    async with try_accept(interaction, defer=False, ephemeral=False) as should_process:
        if not should_process:
            return

        embed_config = await get_embed_config()
        await interaction.response.send_modal(RegistrationEmbedModal(embed_config))


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def post_panel(interaction: discord.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        panel = await registration_panel()
        await interaction.channel.send(**panel)
        await respond(interaction, content="Registration panel posted.")


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def set_registration_snitch(
    interaction: discord.Interaction,
    *,
    snitch: str,
    snitch_group: str
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        await KeyValue.update_or_create(defaults={"value": snitch}, key=cfg.REGISTRATION_SNITCH_NAME_KEY)
        await KeyValue.update_or_create(defaults={"value": snitch_group}, key=cfg.REGISTRATION_SNITCH_GROUP_KEY)
        await cache_snitch_config()
        await respond(
            interaction,

            content=(
                "Successfully updated the registration snitch. Will now listen to snitch hits "
                f"of '{snitch}' on '{snitch_group}'."
            )
        )


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
async def set_duchies(interaction: discord.Interaction) -> None:
    async with try_accept(interaction, defer=False, ephemeral=False) as should_process:
        if not should_process:
            return

        await interaction.response.send_modal(await set_duchy_modal())
