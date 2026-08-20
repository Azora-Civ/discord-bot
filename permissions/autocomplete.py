import discord
from discord import app_commands

from libs.autocomplete import choices
from permissions.models import GroupPermission, PermissionException, Permission


async def namelayer_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:


    db = interaction.client.db
    group_permissions = await GroupPermission.all()
    permissions = await Permission.all()
    permission_exceptions = await PermissionException.all()

    values = {permission.namelayer for permission in group_permissions}
    values.update(permission.namelayer for permission in permissions)
    values.update(permission.namelayer for permission in permission_exceptions)

    return choices(values, current)
