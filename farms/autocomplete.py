import re

import discord
from discord import app_commands

from farms.helpers import split_farm_name
from farms.models import Farm
from libs.autocomplete import choices


async def farm_autocomplete(
    interaction: discord.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:

    farms = await Farm.all()
    return choices((_farm_suggestion_name(farm.name) for farm in farms), current)


def _farm_suggestion_name(name: str) -> str:
    base, layer = split_farm_name(name)

    return base
