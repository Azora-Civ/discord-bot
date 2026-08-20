import discord
from discord import Member
from discord.ext import commands

import config as cfg
from citizens.models import Citizen, Citizenship
from libs.discord_utils.roles import get_role
from libs.exceptions import NotFoundException

ROLE_KEY_MEMBER = "member"
ROLE_KEY_CITIZEN = "citizen"


async def ign_from_user(user: Member) -> str:
    person = Citizen.get_or_none(user_id=user.id)
    if not person:
        raise NotFoundException("User is not registered as a citizen/resident.")

    return person.in_game_name

async def citizenship_role_ids() -> dict[Citizenship | str, int | None]:
    return {
        Citizenship.RESIDENT: cfg.REGISTRATION_RESIDENT_ROLE_ID,
        Citizenship.PRIMARY_CITIZEN: cfg.REGISTRATION_PRIMARY_CITIZEN_ROLE_ID,
        Citizenship.SECONDARY_CITIZEN: cfg.REGISTRATION_SECONDARY_CITIZEN_ROLE_ID,
        ROLE_KEY_CITIZEN: cfg.REGISTRATION_CITIZEN_ROLE_ID,
        ROLE_KEY_MEMBER: cfg.REGISTRATION_MEMBER_ROLE_ID,
    }


async def citizenship_color(bot: commands.Bot, citizenship: Citizenship) -> discord.Color | None:
    role_id = (await citizenship_role_ids()).get(citizenship)
    if role_id is None:
        return None

    role = await get_role(bot, role_id)
    if role is None:
        return None

    return role.color
