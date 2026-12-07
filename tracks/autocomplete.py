import discord
from discord import app_commands

from libs.autocomplete import choices
from tracks.models import RoleTrack


async def track_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    track_names = await RoleTrack.all().values_list("name", flat=True)
    return choices(track_names, current)
