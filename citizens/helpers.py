import logging

import discord
from discord import Member
from discord.ext import commands

import config as cfg
from citizens.models import Citizen, Citizenship
from libs.discord_utils.roles import get_role
from libs.discord_utils.users import get_member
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


async def sync_citizen_member(
    user_id: int,
    citizenship: Citizenship | None = None,
    sync_nickname: bool = False,
) -> None:
    if user_id is None:
        return

    log = logging.getLogger("citizens.sync_citizen_member")

    member = await get_member(user_id)

    if member is None:
        return

    if citizenship is not None and sync_nickname:
        citizen = Citizen.get_or_none(user_id=user_id)
        try:
            await member.edit(nick=citizen.in_game_name)
        except Exception:  # Some Discord HTTP failures are not consistently typed here.
            log.exception("Failed to edit nickname after citizen change: %s", citizen.id)

    try:
        await sync_citizenship_roles(member, citizenship)
    except Exception:  # Some Discord HTTP failures are not consistently typed here.
        log.exception("Failed to update roles after citizen change: %s", user_id)


async def sync_citizenship_roles(member: Member, citizenship: Citizenship | None) -> None:
    role_ids = await citizenship_role_ids(),

    managed_role_ids = {role_id for role_id in role_ids.values() if role_id is not None}
    desired_role_ids = desired_citizenship_role_ids(role_ids, citizenship)

    roles_to_add = [
        role
        for role_id in desired_role_ids
        if (role := member.guild.get_role(role_id)) is not None and role not in member.roles
    ]
    roles_to_remove = [role for role in member.roles if role.id in managed_role_ids and role.id not in desired_role_ids]

    if roles_to_remove:
        await member.remove_roles(
            *roles_to_remove,
            reason="Citizenship changed",
        )
    if roles_to_add:
        await member.add_roles(
            *roles_to_add,
            reason="Citizenship changed",
        )


def desired_citizenship_role_ids(
    role_ids: dict[Citizenship, int | None],
    citizenship: Citizenship | None,
) -> set[int]:
    if citizenship is None:
        return set()

    desired_role_ids = {
        role_ids[ROLE_KEY_MEMBER],
        role_ids.get(citizenship),
    }

    if citizenship in {Citizenship.PRIMARY_CITIZEN, Citizenship.SECONDARY_CITIZEN}:
        desired_role_ids.add(role_ids[ROLE_KEY_CITIZEN])

    return desired_role_ids - {None}
