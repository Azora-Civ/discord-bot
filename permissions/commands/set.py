import discord
from discord import app_commands, Member

from citizens.autocomplete import ign_autocomplete
from citizens.models import Citizen
from discord_utils.messages import respond
from exceptions import BadStateException, NotFoundException
from interactions import try_accept
from permissions.autocomplete import namelayer_autocomplete
from permissions.models import PermissionLevel, GroupPermission, Permission, PermissionException
from permissions.ui.permission_changed import permission_changed_panel


@app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.default_permissions(administrator=True)
async def set(
    cog,
    interaction: discord.Interaction,
    namelayer: str,
    level: PermissionLevel,
    role: discord.Role | None,
    user: Member | None,
    ign: str | None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        if not role or not user or not ign:
            raise BadStateException("Must pass either a role, user or ign.")


        permission = None

        if role is not None:
            permission = await GroupPermission.get_or_none(
                namelayer__iexact=namelayer,
                role_id=role.id,
            ) or GroupPermission(
                namelayer=namelayer,
                role_id=role.id,
            )

        if user is not None:
            citizen = await Citizen.get_from_identifiers(None, user)
            ign = citizen.in_game if citizen is not None else None
            if ign is None:
                raise NotFoundException("Couldn't find citizen.")

        if ign is not None:
            permission = permission or await PermissionException.get_or_none(
                namelayer__iexact=namelayer,
                ign=ign,
            ) or PermissionException(
                namelayer=namelayer,
                ign=ign,
            )

        if Permission is None:
            raise BadStateException("How did you get here?")

        permission.level = level
        await permission.save()

        await respond(
            interaction,
            ephemeral=False,

            **await permission_changed_panel(permission)
        )
