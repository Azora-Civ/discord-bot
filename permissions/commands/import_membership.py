from discord import app_commands

import discord

from libs.exceptions import BadStateException
from libs.interactions import try_accept
from permissions.models import GroupPermission, PermissionException
from permissions.ui.namelayer_import_modal import NameLayerImportModal


@app_commands.checks.has_permissions(administrator=True)
@app_commands.default_permissions(administrator=True)
async def import_memberships(cog, interaction: discord.Interaction) -> None:
    async with try_accept(interaction, defer=False) as should_process:
        if not should_process:
            return

        all_groups = await GroupPermission.all()
        namelayers = [group.namelayer for group in all_groups]

        all_exceptions = await PermissionException.all()
        namelayers.extend([e.namelayer for e in all_exceptions])

        namelayers = list(set(namelayers))

        if not namelayers:
            raise BadStateException("No NameLayers were found.")

        await interaction.response.send_modal(NameLayerImportModal(namelayers))
