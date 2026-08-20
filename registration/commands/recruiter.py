import discord_utils

from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from registration.helpers import require_registration_manager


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

        registration = await cog._registration_from_thread(interaction)
        await require_registration_manager(interaction, registration, "set the recruiter")

        if user is not None:
            recruiter = await cog.bot.db.citizens.fetch_by_user_id(user.id)
        else:
            recruiter = await cog.bot.db.citizens.fetch_by_ign(ign)

        if recruiter is None:
            raise BadRequestException("Recruiter must be an existing citizen.")

        recruiter = await cog.service.select_recruiter(registration, recruiter)
        await cog._update_recruiter_message(registration)
        await interaction.edit_original_response(
            content=(
                f"Recruiter set to `{recruiter.in_game_name}`. "
                "It will be counted if this registration is accepted."
            )
        )
