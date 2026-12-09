import time

import discord
from discord import app_commands

from citizens.models import Citizen
from libs.discord_utils.users import is_registration_reviewer
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from permissions.ui.commands import permission_command_embeds
from registration.helpers import registration_from_thread
from registration.leaderboard import RECRUITING_LEADERBOARD
from registration.models import Recruitment, Registration, RegistrationStatus


@app_commands.describe(force="Approve even if the registration snitch has not been hit.")
async def approve_registration(
    interaction: discord.Interaction,
    *,
    force: bool,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if not await is_registration_reviewer(interaction):
            raise BadRequestException("You are not permitted to approve the registration.")

        registration = await registration_from_thread(interaction)

        citizen = await _accept_registration(registration, force)
        if citizen is not None:
            msg = await permission_command_embeds(ign=citizen.in_game_name)
            msg["content"] = f"Accepted `{citizen.in_game_name}`. Permission commands:"
            await interaction.edit_original_response(**msg)


async def deny_registration(interaction: discord.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if not await is_registration_reviewer(interaction):
            raise BadRequestException("You are not permitted to deny the registration.")

        registration = await registration_from_thread(interaction)

        registration.status = RegistrationStatus.REJECTED
        await registration.save(update_fields=["status"])

        await interaction.edit_original_response(
            content=f"Denied `{registration.in_game_name}`."
        )


async def _accept_registration(
    registration: Registration,
    force: bool,
) -> Citizen | None:
    if registration.status == RegistrationStatus.ACCEPTED:
        return None

    if not force and not registration.data.get("snitch_hit"):
        raise BadRequestException(
            "Registration snitch has not yet been hit. " 
            f"Run `/registration approve force:True` to approve `{registration.in_game_name}` anyway."
        )

    if await Citizen.filter(in_game_name=registration.in_game_name).exists():
        raise BadRequestException("That in-game name already belongs to a citizen!")

    if (
        registration.is_for_self
        and await Citizen.filter(user_id=registration.poster_id).exists()
    ):
        raise BadRequestException("You are already a citizen!")

    citizen = await Citizen.create(
        user_id=registration.poster_id if registration.is_for_self else None,
        in_game_name=registration.in_game_name,
        citizenship=registration.citizenship_type,
    )

    recruiter = None
    if recruiter_id := registration.data.get("recruiter_citizen_id"):
        recruiter = await Citizen.get_or_none(id=recruiter_id)
        if recruiter:
            recruiter.recruitments += 1
            await recruiter.save(update_fields=["data"])
            await Recruitment.create(
                recruiter=recruiter,
                recruit_name=registration.in_game_name,
                recruited_at=int(time.time()),
            )

    registration.status = RegistrationStatus.ACCEPTED
    await registration.save(update_fields=["status"])

    if recruiter:
        await RECRUITING_LEADERBOARD.refresh_live_safely()

    return citizen