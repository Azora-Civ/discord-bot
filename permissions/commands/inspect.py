import discord_utils
from discord_utils import Member

from citizens.helpers import ign_from_user
from libs.interactions import try_accept
from permissions.helpers import (
    corrected_namelayer,
    namelayer_permission_panel,
    resolve_permission_target,
    user_permission_panel,
)
from permissions.ui.panels.commands import permission_command_embeds


async def fix_permissions(
    cog,
    interaction: discord_utils.Interaction,
    *,
    namelayer: str | None,
    user: Member | None,
    ign: str | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if namelayer is not None:
            await corrected_namelayer(cog.bot, namelayer)

        user = user or interaction.user

        msg = await permission_command_embeds(cog.bot, namelayer=namelayer, user=user, ign=ign)
        await interaction.edit_original_response(**msg)


async def list_permissions(
    cog,
    interaction: discord_utils.Interaction,
    *,
    namelayer: str | None,
    user: Member | None,
    ign: str | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if namelayer is not None:
            namelayer = await corrected_namelayer(cog.bot, namelayer)

            await interaction.edit_original_response(
                content=None, **await namelayer_permission_panel(cog.bot, namelayer)
            )
            return

        ign, _name = await resolve_permission_target(
            cog.bot,
            ign=ign,
            user=interaction.user if user is None else user,
        )

        await interaction.edit_original_response(content=None, **await user_permission_panel(cog.bot, ign, ign))


async def my_permissions(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        ign = await ign_from_user(cog.bot, interaction.user)
        await interaction.edit_original_response(
            content=None,
            **await user_permission_panel(cog.bot, ign, ign),
        )
