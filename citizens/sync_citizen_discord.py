import logging

from discord import Member

from citizens.helpers import citizenship_role_ids, ROLE_KEY_MEMBER, ROLE_KEY_CITIZEN
from citizens.models import Citizenship, Citizen
from libs.discord_utils.users import get_member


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
