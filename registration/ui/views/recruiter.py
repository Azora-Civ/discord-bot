import discord_utils

from citizens.models import Citizen
from libs.exceptions import BadRequestException, BadStateException
from libs.interactions import try_accept
from registration.helpers import require_registration_manager
from registration.models import Registration, RegistrationStatus


class RegistrationRecruiterView(discord_utils.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord_utils.ui.select(
        cls=discord_utils.ui.UserSelect,
        placeholder="Select recruiter",
        min_values=1,
        max_values=1,
        custom_id="registration_recruiter_view:select_recruiter",
    )
    async def select_recruiter(
        self,
        interaction: discord_utils.Interaction,
        select: discord_utils.ui.UserSelect,
    ) -> None:
        async with try_accept(interaction) as should_process:
            if not should_process:
                return

            registration = next(
                (
                    registration
                    for registration in await Registration.all()
                    if registration.data.get("thread_id") == interaction.channel_id
                ),
                None,
            )
            if registration is None:
                raise BadStateException("Registration not found.")

            if registration.status != RegistrationStatus.PENDING:
                raise BadStateException("Recruiter can only be selected for a pending registration.")

            await require_registration_manager(interaction, registration, "select the recruiter")

            user = select.values[0]
            recruiter = await Citizen.get_or_none(user_id=user.id)
            if recruiter is None:
                raise BadRequestException("Selected user is not a linked citizen.")

            recruiter = await interaction.client.services.registrations.select_recruiter(registration, recruiter)
            await interaction.edit_original_response(
                content=(
                    f"Recruiter set to `{recruiter.in_game_name}`. "
                    "It will be counted if this registration is accepted."
                )
            )


async def registration_recruiter_panel(registration) -> dict[str, object]:
    if registration.status != RegistrationStatus.PENDING:
        return {"content": "Recruiter selection is closed for this registration.", "view": None}

    current_recruiter = "Not selected"
    recruiter_id = registration.data.get("recruiter_citizen_id")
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
