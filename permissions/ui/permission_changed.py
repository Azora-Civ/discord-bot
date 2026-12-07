from discord import Colour, Embed

from libs.discord_utils.formatting import citizen_mention, role_mention
from permissions.models import BasePermission, GroupPermission, PermissionException, PermissionLevel


async def permission_changed_panel(permission: BasePermission):
    is_group = isinstance(permission, GroupPermission)
    is_delete = permission.level == PermissionLevel.DEFAULT

    if is_group:
        permission: GroupPermission = permission
        mention = role_mention(permission.role_id)
    else:
        permission: PermissionException = permission
        mention = await citizen_mention(permission.ign)


    description = f"Set permissions for {mention} to {permission.namelayer} {permission.level.name}"
    if is_delete:
        description += f"Removed permission for {mention} to {permission.namelayer}"

    embed = Embed(
        title="Permission Set",
        colour=Colour.red() if is_delete else Colour.blue(),
        description=description
    )

    return {
        "embed": embed,
    }
