import discord
from discord import app_commands

from citizens.models import Citizen
from creative.models import CreativeAccess
from libs.autocomplete import choices


async def player_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """In-game names of citizens and of everyone else the creative server knows."""
    names = await Citizen.all().values_list("in_game_name", flat=True)
    names += await CreativeAccess.filter(citizen_id=None).values_list("name", flat=True)
    return choices(names, current.strip())
