import asyncio
import logging
from datetime import datetime, timedelta

import discord

from citizens.models import Citizen
from libs.discord_utils.formatting import discord_mention
from libs.discord_utils.users import is_registration_reviewer
from libs.exceptions import BadRequestException, BadStateException
from libs.log_channel import REMOVAL, report
from registration.models import Registration


async def require_registration_manager(
    interaction: discord.Interaction,
    registration: Registration,
    action: str,
) -> None:
    if registration.poster_id == interaction.user.id or await is_registration_reviewer(interaction):
        return

    raise BadRequestException(f"You are not permitted to {action}.")

def applicant_label(registration: Registration) -> str:
    """Who an application is for, for the logs channel."""
    mention, name = discord_mention(registration.poster_id), f"`{registration.in_game_name}`"
    return f"{mention} ({name})" if registration.is_for_self else f"{name} (submitted by {mention})"


async def registration_by_thread_id(thread_id: int) -> Registration | None:
    # thread_id lives in the JSON data column, so it can't be filtered in SQL.
    return next(
        (registration for registration in await Registration.all() if registration.thread_id == thread_id),
        None,
    )


async def forget_registration_of_deleted_thread(
    registration: Registration, reason: str = "deleted", actor: discord.abc.User | None = None
) -> None:
    logging.getLogger(__name__).info(
        "Registration thread %s was %s; removing registration %s (%s)",
        registration.thread_id,
        reason,
        registration.id,
        registration.in_game_name,
    )
    # Discord can report the same thread more than once; only the first one still finds it.
    if await Registration.filter(id=registration.id).delete():
        report(
            "Registration closed",
            f"{applicant_label(registration)}: its thread was {reason} before a decision.",
            actor=actor,
            colour=REMOVAL,
        )


async def handle_archived_registration_thread(
    registration: Registration,
    thread: discord.Thread,
    archived_at: datetime | None,
) -> bool:
    """A person archiving the thread closes the registration; Discord's inactivity auto-archive does not,
    so the thread is reopened instead. Returns True if the registration was removed."""
    by_member, member = await _archived_by_member(thread, archived_at)
    if by_member:
        await forget_registration_of_deleted_thread(registration, reason="archived", actor=member)
        return True

    log = logging.getLogger(__name__)
    try:
        await thread.edit(archived=False)
        log.info("Reopened auto-archived registration thread %s (%s)", thread.id, registration.in_game_name)
    except discord.HTTPException:
        log.exception("Could not reopen auto-archived registration thread %s", thread.id)
    return False


AUDIT_LOG_MATCH_WINDOW = timedelta(minutes=1)
AUDIT_LOG_RETRIES = 3
AUDIT_LOG_RETRY_SECONDS = 2


async def _archived_by_member(
    thread: discord.Thread, archived_at: datetime | None
) -> tuple[bool, discord.abc.User | None]:
    """Whether a person archived it, and who if known.
    Manual archives leave a thread_update audit log entry; Discord's auto-archive leaves none."""
    if archived_at is None:
        return False, None

    # Entries can show up a moment after the event, so retry while the archive is fresh.
    fresh = discord.utils.utcnow() - archived_at < AUDIT_LOG_MATCH_WINDOW
    attempts = AUDIT_LOG_RETRIES if fresh else 1

    try:
        for attempt in range(attempts):
            async for entry in thread.guild.audit_logs(
                action=discord.AuditLogAction.thread_update,
                after=archived_at - AUDIT_LOG_MATCH_WINDOW,
                limit=100,
            ):
                if (
                    entry.target is not None
                    and entry.target.id == thread.id
                    and getattr(entry.after, "archived", None) is True
                    and abs(entry.created_at - archived_at) <= AUDIT_LOG_MATCH_WINDOW
                ):
                    return True, entry.user
            if attempt + 1 < attempts:
                await asyncio.sleep(AUDIT_LOG_RETRY_SECONDS)
    except discord.Forbidden:
        logging.getLogger(__name__).warning(
            "Missing View Audit Log permission; treating the archive of thread %s as manual", thread.id
        )
        return True, None

    return False, None


async def registration_from_thread(interaction: discord.Interaction) -> Registration:
    registration = await registration_by_thread_id(interaction.channel_id)
    if registration is None:
        raise BadStateException("This command must be used in a pending registration thread.")
    return registration

async def submit_citizen_application(registration: Registration) -> Registration:
    registration.in_game_name = registration.in_game_name.strip()
    registration.data["about"] = registration.data.get("about", "").strip()

    if not registration.in_game_name:
        raise BadRequestException("In-game name cannot be empty.")

    if not registration.data.get("duchy_name"):
        raise BadRequestException("Choose a duchy/city preference.")

    existing = await Registration.get_or_none(id=registration.id) if registration.id else None

    if registration.is_for_self and await Citizen.get_or_none(user_id=registration.poster_id):
        raise BadRequestException("You are already a citizen!")

    if await Citizen.get_or_none(in_game_name=registration.in_game_name):
        raise BadRequestException("That in-game name already belongs to a citizen!")

    conflict = (
        await Registration.get_or_none(poster_id=registration.poster_id) if registration.is_for_self else None
    )
    if conflict is not None and conflict.id != registration.id:
        raise BadRequestException("You already have a citizen application!")

    conflict = await Registration.get_or_none(in_game_name=registration.in_game_name)
    if conflict is not None and conflict.id != registration.id:
        raise BadRequestException("That in-game name is already used in another application!")

    if existing is not None and existing.in_game_name != registration.in_game_name:
        registration.data["snitch_hit"] = False

    await registration.save()
    return registration

async def refresh_active_registration_posts() -> None:
    registrations = await Registration.all()
    if not registrations:
        return

    from registration.listeners.registration_changed import update_registration_message

    log = logging.getLogger("citizens.refresh_active_registration_posts")

    log.info("Refreshing %d active registration post(s)", len(registrations))
    for registration in registrations:
        try:
            await update_registration_message(registration)
        except Exception:
            log.exception("Failed to refresh registration post: %s", registration.id)
