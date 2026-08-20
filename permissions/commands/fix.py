import discord
from discord import app_commands, Member

from citizens.autocomplete import ign_autocomplete
from interactions import try_accept
from permissions.autocomplete import namelayer_autocomplete
from permissions.ui.commands import permission_command_embeds


@app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.default_permissions(administrator=True)
async def fix(
    cog,
    interaction: discord.Interaction,
    *,
    namelayer: str | None,
    user: Member | None,
    ign: str | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        user = user or interaction.user

        msg = await permission_command_embeds(namelayer=namelayer, user=user, ign=ign)
        await interaction.edit_original_response(**msg)