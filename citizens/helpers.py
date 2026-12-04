import discord

import config as cfg
from citizens.models import Citizenship
from libs.discord_utils.roles import get_role

ROLE_KEY_MEMBER = "member"
ROLE_KEY_CITIZEN = "citizen"


def citizenship_role_ids() -> dict[Citizenship | str, int | None]:
    return {
        Citizenship.RESIDENT: cfg.REGISTRATION_RESIDENT_ROLE_ID,
        Citizenship.PRIMARY_CITIZEN: cfg.REGISTRATION_PRIMARY_CITIZEN_ROLE_ID,
        Citizenship.SECONDARY_CITIZEN: cfg.REGISTRATION_SECONDARY_CITIZEN_ROLE_ID,
        ROLE_KEY_CITIZEN: cfg.REGISTRATION_CITIZEN_ROLE_ID,
        ROLE_KEY_MEMBER: cfg.REGISTRATION_MEMBER_ROLE_ID,
    }


async def citizenship_color(citizenship: Citizenship) -> discord.Color | None:
    role_id = citizenship_role_ids().get(citizenship)
    if role_id is None:
        return None

    role = await get_role(role_id)
    if role is None:
        return None

    return role.color
