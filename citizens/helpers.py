import discord
from discord import app_commands

from citizens import settings as citizen_settings
from citizens.models import Citizenship
from libs.discord_utils.roles import get_role

CITIZENSHIP_CHOICES = [
    app_commands.Choice(name=citizenship.display_name, value=citizenship.value) for citizenship in Citizenship
]


def citizenship_role_id(citizenship: Citizenship) -> int | None:
    """The role that identifies a citizenship level (also used for its colour)."""
    return {
        Citizenship.RESIDENT: citizen_settings.RESIDENT_ROLE.value,
        Citizenship.CITIZEN: citizen_settings.CITIZEN_ROLE.value,
        Citizenship.PRIMARY_CITIZEN: citizen_settings.PRIMARY_CITIZEN_ROLE.value,
    }[citizenship]


def desired_citizenship_role_ids(citizenship: Citizenship | None) -> set[int]:
    """Every role a member with this citizenship should have. Primary Azorians also get the Azorian role."""
    if citizenship is None:
        return set()

    role_ids = {citizen_settings.MEMBER_ROLE.value, citizenship_role_id(citizenship)}
    if citizenship == Citizenship.PRIMARY_CITIZEN:
        role_ids.add(citizenship_role_id(Citizenship.CITIZEN))
    return role_ids - {None}


def managed_citizenship_role_ids() -> set[int]:
    """Roles the bot adds and removes, including the retired secondary-citizen role."""
    role_ids = {citizen_settings.MEMBER_ROLE.value, citizen_settings.LEGACY_SECONDARY_ROLE.value}
    role_ids.update(citizenship_role_id(citizenship) for citizenship in Citizenship)
    return role_ids - {None}


async def citizenship_color(citizenship: Citizenship) -> discord.Color | None:
    role_id = citizenship_role_id(citizenship)
    if role_id is None:
        return None

    role = await get_role(role_id)
    if role is None:
        return None

    return role.color
