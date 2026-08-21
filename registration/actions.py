import discord_utils
from discord_utils.users import is_citizen_mod

from citizens.models import Citizen
from libs.exceptions import BadRequestException, BadStateException
from permissions.ui.commands import permission_command_embeds
from registration.models import Registration


async def registration_from_thread(interaction: discord_utils.Interaction) -> Registration:
    registration = next(
        (
            registration
            for registration in await Registration.all()
            if registration.data.get("thread_id") == interaction.channel_id
        ),
        None,
    )
    if registration is None:
        raise BadStateException("This command must be used in a pending registration thread.")
    return registration


async def require_mod(interaction: discord_utils.Interaction, action: str) -> None:
    if not await is_citizen_mod(interaction):
        raise BadRequestException(f"You are not permitted to {action} the registration.")


async def send_permission_commands(interaction: discord_utils.Interaction, citizen: Citizen | None) -> None:
    if citizen is None:
        await interaction.edit_original_response(content="Registration was already accepted.")
        return

    msg = await permission_command_embeds(ign=citizen.in_game_name)
    msg["content"] = f"Accepted `{citizen.in_game_name}`. Permission commands:"
    await interaction.edit_original_response(**msg)
