import discord_utils
from discord_utils import app_commands

from citizens.autocomplete import ign_autocomplete
from citizens.models import Citizen
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from registration.actions import registration_from_thread
from registration.forum_posts import update_recruiter_message
from registration.helpers import require_registration_manager


@app_commands.describe(
    user="Discord user for the recruiting citizen.",
    ign="In-game name for the recruiting citizen.",
)
@app_commands.autocomplete(ign=ign_autocomplete)
async def set_recruiter(
    cog,
    interaction: discord_utils.Interaction,
    *,
    user: discord_utils.Member | None,
    ign: str | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if (user is None) == (ign is None):
            raise BadRequestException("Pass exactly one recruiter: user or ign.")

        registration = await registration_from_thread(interaction)
        await require_registration_manager(interaction, registration, "set the recruiter")

        if user is not None:
            recruiter = await Citizen.get_or_none(user_id=user.id)
        else:
            recruiter = await Citizen.get_or_none(in_game_name=ign)

        if recruiter is None:
            raise BadRequestException("Recruiter must be an existing citizen.")

        recruiter = await cog.service.select_recruiter(registration, recruiter)
        await update_recruiter_message(cog, registration)
        await interaction.edit_original_response(
            content=(
                f"Recruiter set to `{recruiter.in_game_name}`. "
                "It will be counted if this registration is accepted."
            )
        )
