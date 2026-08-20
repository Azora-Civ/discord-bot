import re

import discord_utils
from discord_utils import app_commands

from libs.autocomplete import choices

FARM_LAYER_REGEX = re.compile(r"^(?P<base>.+?)\s+L\d+$", re.IGNORECASE)


async def farm_autocomplete(
    interaction: discord_utils.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    service = getattr(interaction.client, "farm_service", None)
    farms = await service.fetch_all() if service is not None else await interaction.client.db.farms.fetch_all()
    return choices((_farm_suggestion_name(farm.name) for farm in farms), current)


def _farm_suggestion_name(name: str) -> str:
    if match := FARM_LAYER_REGEX.match(name.strip()):
        return match.group("base").strip()

    return name
