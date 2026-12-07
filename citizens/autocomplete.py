import discord
from discord import app_commands

from citizens.models import Citizen
from libs.autocomplete import choices
from permissions.models import Permission, PermissionException


async def ign_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    citizen_ign = await Citizen.all().values_list("in_game_name", flat=True)
    permission_ign = await Permission.all().values_list("ign", flat=True)
    permission_exceptions_ign = await PermissionException.all().values_list("ign", flat=True)

    values = set()
    values.update(citizen_ign)
    values.update(permission_ign)
    values.update(permission_exceptions_ign)

    return choices(values, current)
