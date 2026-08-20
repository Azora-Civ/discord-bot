import discord
from discord import app_commands

from libs.autocomplete import choices


async def ign_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    db = interaction.client.db
    citizens = await db.citizens.fetch_all()
    permissions = await db.permissions.fetch_all()
    permission_exceptions = await db.permission_exceptions.fetch_all()

    values = {citizen.in_game_name for citizen in citizens}
    values.update(permission.ign for permission in permissions)
    values.update(permission.ign for permission in permission_exceptions)

    return choices(values, current)
