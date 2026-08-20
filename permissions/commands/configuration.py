import discord_utils
from discord_utils import Member

from citizens.helpers import ign_from_user
from libs.discord_utils import is_mod
from libs.exceptions import BadRequestException, BadStateException
from libs.interactions import try_accept
from permissions.group_model import GroupPermission
from permissions.helpers import resolve_permission_target
from permissions.models import Permission, PermissionLevel
from permissions.ui.modals import NameLayerImportModal
from permissions.ui.panels.configured import configured_permissions_panel


async def set_permission(
    cog,
    interaction: discord_utils.Interaction,
    *,
    namelayer: str,
    level: PermissionLevel,
    role: discord_utils.Role | None,
    user: Member | None,
    ign: str | None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        if role is not None:
            await cog.service.update_group_permission(
                GroupPermission(
                    namelayer=namelayer,
                    role_id=role.id,
                    level=level,
                )
            )

            await interaction.edit_original_response(
                content=(
                    f"Successfully updated permissions for users with {role.mention} "
                    f"to {namelayer} {level.name}."
                )
            )
            return

        ign, name = await resolve_permission_target(cog.bot, ign=ign, user=user)

        await cog.service.update_user_permission(
            Permission(
                namelayer=namelayer,
                ign=ign,
                level=level,
            )
        )

        await interaction.edit_original_response(
            content=f"Successfully updated permissions for user {name} to {namelayer} {level.name}."
        )


async def configured_permissions(
    cog,
    interaction: discord_utils.Interaction,
    *,
    role: discord_utils.Role | None,
    user: Member | None,
    ign: str | None,
    namelayer: str | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if not await is_mod(interaction):
            raise BadRequestException("You are not permitted to list configured permissions.")

        if user is not None and ign is not None:
            raise BadRequestException("Pass either a user or an IGN, not both.")

        if user is not None:
            ign = await ign_from_user(cog.bot, user)

        group_permissions = await cog.bot.db.group_permissions.fetch_all()
        user_permissions = await cog.bot.db.permission_exceptions.fetch_all()

        msg = configured_permissions_panel(
            group_permissions=group_permissions,
            user_permissions=user_permissions,
            role_filter=role,
            ign_filter=ign.strip() if ign else None,
            namelayer_filter=namelayer.strip() if namelayer else None,
        )
        response = await interaction.edit_original_response(content=None, **msg)
        if view := msg.get("view"):
            view.message = response


async def import_memberships(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction, defer=False) as should_process:
        if not should_process:
            return

        all_groups = await cog.bot.db.group_permissions.fetch_all()
        namelayers = list({group.namelayer for group in all_groups})

        if not namelayers:
            raise BadStateException("No NameLayers were found.")

        await interaction.response.send_modal(NameLayerImportModal(namelayers))
