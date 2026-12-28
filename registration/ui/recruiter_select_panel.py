import discord

from citizens.models import Citizen
from libs.discord_utils.formatting import citizen_label
from libs.exceptions import BadRequestException, BadStateException
from libs.interactions import try_accept
from libs.log_channel import report
from registration.helpers import applicant_label, registration_from_thread, require_registration_manager
from registration.models import Registration, RegistrationStatus


async def registration_recruiter_panel(registration) -> dict[str, object]:
    if registration.status != RegistrationStatus.PENDING:
        return {"content": "Recruiter selection is closed for this registration.", "view": None}

    current_recruiter = "Not selected"
    recruiter_id = registration.recruiter_citizen_id
    if recruiter_id is not None:
        recruiter = await Citizen.get_or_none(id=recruiter_id)
        current_recruiter = f"`{recruiter.in_game_name}`" if recruiter is not None else "Unknown citizen"

    return {
        "content": (
            "Select which citizen recruited this applicant. "
            "The applicant, mods, and admins can use this dropdown.\n"
            f"Current recruiter: {current_recruiter}"
        ),
        "view": RegistrationRecruiterView(),
    }

class RegistrationRecruiterView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.select(
        cls=discord.ui.UserSelect,
        placeholder="Select recruiter",
        min_values=1,
        max_values=1,
        custom_id="registration_recruiter_view:select_recruiter",
    )
    async def select_recruiter(
        self,
        interaction: discord.Interaction,
        select: discord.ui.UserSelect,
    ) -> None:
        async with try_accept(interaction) as should_process:
            if not should_process:
                return

            registration = await registration_from_thread(interaction)

            if registration.status != RegistrationStatus.PENDING:
                raise BadStateException("Recruiter can only be selected for a pending registration.")

            await require_registration_manager(interaction, registration, "select the recruiter")

            user = select.values[0]
            recruiter = await Citizen.get_or_none(user_id=user.id)
            if recruiter is None:
                raise BadRequestException("Selected user is not a linked citizen.")

            recruiter = await select_recruiter(registration, recruiter, interaction.user)
            await interaction.edit_original_response(
                content=(
                    f"Recruiter set to `{recruiter.in_game_name}`. "
                    "It will be counted if this registration is accepted."
                )
            )


async def select_recruiter(registration: Registration, recruiter: Citizen, actor: discord.abc.User) -> Citizen:
    if registration.status != RegistrationStatus.PENDING:
        raise BadStateException("Recruiter can only be selected for a pending registration.")

    old_id = registration.recruiter_citizen_id
    registration.recruiter_citizen_id = recruiter.id
    await registration.save(update_fields=["data"])
    if old_id != recruiter.id:
        old = await Citizen.get_or_none(id=old_id) if old_id is not None else None
        report(
            "Registration recruiter set",
            f"{applicant_label(registration)}: {citizen_label(old) if old else '*none*'} → {citizen_label(recruiter)}",
            actor=actor,
        )
    return recruiter
