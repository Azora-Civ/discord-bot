import discord
from discord import app_commands

import config as cfg
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.key_value import KeyValue


@app_commands.checks.has_permissions(administrator=True)
@app_commands.default_permissions(administrator=True)
async def set_farmers_mod(interaction: discord.Interaction, *, role: discord.Role) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        if role.is_default():
            raise BadRequestException("@everyone cannot be the farmers mod role.")

        await KeyValue.set_int(cfg.FARMS_MOD_ROLE_ID_KEY, role.id)
        await respond(
            interaction,

            content=f"Farm changes can now be made by users with {role.mention}.",
        )
