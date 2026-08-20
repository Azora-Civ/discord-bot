import discord_utils

from citizens.models import Citizen
from libs.discord_utils import is_mod
from libs.exceptions import BadRequestException, BadStateException
from permissions.ui.panels.commands import permission_command_embeds
from registration.models import Registration


async def registration_from_thread(cog, interaction: discord_utils.Interaction) -> Registration:
    registration = await cog.bot.db.registrations.fetch_by_thread_id(interaction.channel_id)
    if registration is None:
        raise BadStateException("This command must be used in a pending registration thread.")
    return registration


async def require_mod(interaction: discord_utils.Interaction, action: str) -> None:
    if not await is_mod(interaction):
        raise BadRequestException(f"You are not permitted to {action} the registration.")


async def send_permission_commands(cog, interaction: discord_utils.Interaction, citizen: Citizen | None) -> None:
    if citizen is None:
        await interaction.edit_original_response(content="Registration was already accepted.")
        return

    msg = await permission_command_embeds(cog.bot, ign=citizen.in_game_name)
    msg["content"] = f"Accepted `{citizen.in_game_name}`. Permission commands:"
    response = await interaction.edit_original_response(**msg)
    if view := msg.get("view"):
        view.message = response
