import logging

import discord

from citizens.models import Citizen
from discord_utils.users import is_citizen_mod
from libs.exceptions import BadRequestException, BadStateException
from registration.listeners.registration_changed import update_registration_message
from registration.models import Registration, RegistrationStatus


async def require_registration_manager(
    interaction: discord.Interaction,
    registration: Registration,
    action: str,
) -> None:
    if registration.poster_id == interaction.user.id or await is_citizen_mod(interaction):
        return

    raise BadRequestException(f"You are not permitted to {action}.")

async def registration_from_thread(interaction: discord.Interaction) -> Registration:
    registration = next(
        (
            registration
            for registration in await Registration.all()
            if registration.thread_id == interaction.channel_id
        ),
        None,
    )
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


async def select_recruiter(registration: Registration, recruiter: Citizen) -> Citizen:
    if registration.status != RegistrationStatus.PENDING:
        raise BadStateException("Recruiter can only be selected for a pending registration.")

    registration.data["recruiter_citizen_id"] = recruiter.id
    await registration.save(update_fields=["data"])
    return recruiter

async def refresh_active_registration_posts() -> None:
    registrations = await Registration.all()
    if not registrations:
        return

    log = logging.getLogger("citizens.refresh_active_registration_posts")

    log.info("Refreshing %d active registration post(s)", len(registrations))
    for registration in registrations:
        try:
            await update_registration_message(registration)
        except Exception:
            log.exception("Failed to refresh registration post: %s", registration.id)
