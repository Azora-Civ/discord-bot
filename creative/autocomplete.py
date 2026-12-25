import discord
from discord import app_commands

import globals
from citizens.models import Citizen
from creative.models import CreativeAccess
from libs.autocomplete import MAX_CHOICES


async def player_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    """Citizens, found by in-game or Discord name, and everyone else the creative server knows."""
    labels = {}
    for citizen in await Citizen.all():
        member = globals.guild.get_member(citizen.user_id) if citizen.user_id is not None else None
        suffix = f" (@{member.display_name})" if member and member.display_name != citizen.in_game_name else ""
        labels[citizen.in_game_name] = citizen.in_game_name + suffix
    for name in await CreativeAccess.filter(citizen_id=None).values_list("name", flat=True):
        labels.setdefault(name, name)

    current = current.strip().removeprefix("@").casefold()
    matches = [(name, label) for name, label in labels.items() if current in label.casefold()]
    matches.sort(key=lambda match: (not match[0].casefold().startswith(current), match[0].casefold()))
    return [app_commands.Choice(name=label[:100], value=name[:100]) for name, label in matches[:MAX_CHOICES]]
