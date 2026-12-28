"""Who may use the macros: citizens with a linked Discord user that has one of the configured roles."""

from collections.abc import Iterable

import discord

import globals
from citizens.models import Citizen
from libs.discord_utils.users import get_member, has_role_or_admin
from macros.settings import MOD_ROLES, USER_ROLES

NOT_A_CITIZEN = "You are not registered as a citizen under this in-game name. Ask a mod for help."
NO_DISCORD = "Your citizenship is not linked to a Discord user. Ask a mod for help."
NOT_IN_SERVER = "You are not in the Azora Discord server."
NO_ROLE = "You don't have a Discord role that can use the macros."


class Unavailable(Exception):
    """Discord can't tell right now, which must not be mistaken for having no access."""


def has_any_role(role_ids: Iterable[int], allowed: Iterable[int] | None) -> bool:
    return not set(role_ids).isdisjoint(allowed or ())


async def refusal(citizen: Citizen | None) -> str | None:
    """Why they can't use the macros, for them to read. None if they can."""
    if citizen is None:
        return NOT_A_CITIZEN
    if citizen.user_id is None:
        return NO_DISCORD
    if not globals.bot.is_ready():
        raise Unavailable
    try:
        member = await get_member(citizen.user_id)
    except discord.HTTPException as error:
        raise Unavailable from error
    if member is None:
        return NOT_IN_SERVER
    return None if has_any_role((role.id for role in member.roles), USER_ROLES.value) else NO_ROLE


async def find_citizen(name: str) -> Citizen | None:
    # In-game names are case-insensitive, and relayed names don't always match the stored casing.
    return await Citizen.filter(in_game_name__iexact=name).first()


def is_macros_mod(interaction: discord.Interaction) -> bool:
    return has_role_or_admin(interaction, MOD_ROLES.value)
