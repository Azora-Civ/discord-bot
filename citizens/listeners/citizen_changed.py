import logging

from discord import Guild, Member, Role
from tortoise.signals import post_delete, pre_save

from citizens.helpers import desired_citizenship_role_ids, managed_citizenship_role_ids
from citizens.models import Citizen, Citizenship
from libs.discord_utils.users import get_member
from libs.exceptions import BadRequestException
from libs.log_channel import AUTOMATIC, lines_or_more, report

# Saving only these fields never needs validation or a Discord role sync.
NO_SYNC_FIELDS = {"last_online", "data", "citizenship_locked", "citizenship_locked_until"}


@pre_save(Citizen)
async def citizen_pre_save(sender, instance: Citizen, using_db, update_fields):
    if update_fields is not None and set(update_fields) <= NO_SYNC_FIELDS:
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
    await sync_citizen_member(
        instance.user_id,
        instance.citizenship,
        nickname=instance.in_game_name if is_create else None,
    )
    if not is_create and old_citizen.user_id != instance.user_id:
        await sync_citizen_member(old_citizen.user_id, None)


@post_delete(Citizen)
async def citizen_post_delete(sender, instance: Citizen, using_db):
    if instance.user_id is None:
        return

    await sync_citizen_member(instance.user_id, None)


async def sync_citizen_member(
    user_id: int,
    citizenship: Citizenship | None = None,
    nickname: str | None = None,
) -> None:
    if user_id is None:
        return

    log = logging.getLogger("citizens.sync_citizen_member")

    member = await get_member(user_id)

    if member is None:
        return

    if citizenship is not None and nickname is not None:
        try:
            await member.edit(nick=nickname)
        except Exception:  # Some Discord HTTP failures are not consistently typed here.
            log.warning("Failed to set the nickname of <@%s> after a citizen change", user_id, exc_info=True)

    try:
        await sync_citizenship_roles(member, citizenship)
    except Exception:  # Some Discord HTTP failures are not consistently typed here.
        log.warning("Failed to update the roles of <@%s> after a citizen change", user_id, exc_info=True)


async def sync_citizenship_roles(
    member: Member,
    citizenship: Citizenship | None,
    reason: str = "Citizenship changed",
) -> tuple[list[Role], list[Role]]:
    """Give the member exactly the managed roles their citizenship calls for. Returns (added, removed)."""
    managed_role_ids = managed_citizenship_role_ids()
    desired_role_ids = desired_citizenship_role_ids(citizenship)

    roles_to_add = [
        role
        for role_id in desired_role_ids
        if (role := member.guild.get_role(role_id)) is not None and role not in member.roles
    ]
    roles_to_remove = [role for role in member.roles if role.id in managed_role_ids and role.id not in desired_role_ids]

    if roles_to_remove:
        await member.remove_roles(*roles_to_remove, reason=reason)
    if roles_to_add:
        await member.add_roles(*roles_to_add, reason=reason)
    return roles_to_add, roles_to_remove


async def sync_all_citizenship_roles(guild: Guild) -> int:
    """Check every guild member against the citizens table and fix their roles. Returns members changed."""
    log = logging.getLogger("citizens.sync_all_citizenship_roles")

    rows = await Citizen.filter(user_id__not_isnull=True).values_list("user_id", "citizenship")
    citizenship_by_user = {user_id: Citizenship(citizenship) for user_id, citizenship in rows}
    if not citizenship_by_user:
        # An empty table is far more likely a broken database than a town with no citizens;
        # syncing would strip every member's roles.
        log.warning("No linked citizens found; skipping role sync")
        return 0

    if not guild.chunked:
        await guild.chunk()

    changes = []
    for member in guild.members:
        if member.bot:
            continue
        try:
            added, removed = await sync_citizenship_roles(
                member, citizenship_by_user.get(member.id), reason="Daily role sync"
            )
        except Exception:  # one failing member must not stop the rest
            log.warning("Daily role sync failed for %s", member.mention, exc_info=True)
            continue
        if added or removed:
            role_changes = [f"+{role.mention}" for role in added] + [f"−{role.mention}" for role in removed]
            changes.append(f"{member.mention}: {' '.join(role_changes)}")

    if changes:
        report("Daily role sync", lines_or_more(changes), colour=AUTOMATIC)
    return len(changes)
