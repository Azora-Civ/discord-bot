import logging

from discord import Member
from discord_utils.users import get_member
from exceptions import BadRequestException
from tortoise.signals import post_delete, pre_save

from citizens.helpers import ROLE_KEY_CITIZEN, ROLE_KEY_MEMBER, citizenship_role_ids
from citizens.models import Citizen, Citizenship


@pre_save(Citizen)
async def citizen_pre_save(sender, instance: Citizen, using_db, update_fields):
    if update_fields is not None and set(update_fields) <= {"last_online", "recruitments"}:
        return

    # ===== IGN =====
    if not instance.in_game_name:
        raise BadRequestException("In-game name cannot be empty.")

    instance.in_game_name = instance.in_game_name.strip()
    other_citizen = await Citizen.get_or_none(in_game_name=instance.in_game_name)
    if other_citizen is not None and other_citizen.id != instance.id:
        raise BadRequestException("That in-game name already belongs to another citizen.")

    # ===== User ID =====
    other_citizen = await Citizen.get_or_none(user_id=instance.user_id) if instance.user_id is not None else None
    if other_citizen is not None and other_citizen.id != instance.id:
        raise BadRequestException("That Discord user already belongs to another citizen.")

    # ===== Update Roles =====
    old_citizen = await Citizen.get_or_none(id=instance.id) if instance.user_id is not None else None
    is_create = old_citizen is None
    await sync_citizen_member(instance.user_id, instance.citizenship, sync_nickname=is_create)
    if not is_create and old_citizen.user_id != instance.user_id:
        await sync_citizen_member(old_citizen.user_id, None, sync_nickname=False)


@post_delete(Citizen)
async def citizen_post_delete(sender, instance: Citizen, using_db):
    if instance.user_id is None:
        return

    await sync_citizen_member(instance.user_id, None, sync_nickname=False)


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
        citizen = await Citizen.get_or_none(user_id=user_id)
        try:
            await member.edit(nick=citizen.in_game_name)
        except Exception:  # Some Discord HTTP failures are not consistently typed here.
            log.exception("Failed to edit nickname after citizen change: %s", citizen.id)

    try:
        await sync_citizenship_roles(member, citizenship)
    except Exception:  # Some Discord HTTP failures are not consistently typed here.
        log.exception("Failed to update roles after citizen change: %s", user_id)


async def sync_citizenship_roles(member: Member, citizenship: Citizenship | None) -> None:
    role_ids = await citizenship_role_ids()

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
