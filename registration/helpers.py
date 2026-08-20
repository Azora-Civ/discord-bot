import discord_utils

from libs.discord_utils import is_mod
from libs.exceptions import BadRequestException
from registration.models import Registration


async def can_manage_registration(interaction: discord_utils.Interaction, registration: Registration) -> bool:
    return registration.poster_id == interaction.user.id or await is_mod(interaction)


async def require_registration_manager(
    interaction: discord_utils.Interaction,
    registration: Registration,
    action: str,
) -> None:
    if await can_manage_registration(interaction, registration):
        return

    raise BadRequestException(f"You are not permitted to {action}.")
