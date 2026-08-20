import discord_utils
from discord_utils import app_commands

from libs.autocomplete import choices


async def namelayer_autocomplete(
    interaction: discord_utils.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    db = interaction.client.db
    group_permissions = await db.group_permissions.fetch_all()
    permissions = await db.permissions.fetch_all()
    permission_exceptions = await db.permission_exceptions.fetch_all()

    values = {permission.namelayer for permission in group_permissions}
    values.update(permission.namelayer for permission in permissions)
    values.update(permission.namelayer for permission in permission_exceptions)

    return choices(values, current)
