import discord_utils
from discord_utils import app_commands

from libs.exceptions import BadStateException
from libs.interactions import try_accept
from registration.actions import registration_from_thread, require_mod, send_permission_commands
from registration.forum_posts import update_registration_message


@app_commands.describe(force="Approve even if the registration snitch has not been hit.")
async def approve_registration(cog, interaction: discord_utils.Interaction, *, force: bool) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        await require_mod(interaction, "approve")
        registration = await registration_from_thread(interaction)
        if not registration.data.get("snitch_hit", False) and not force:
            raise BadStateException(
                "Registration snitch has not yet been hit. "
                f"Run `/registration approve force:True` to approve `{registration.in_game_name}` anyway."
            )

        citizen = await cog.service.accept_registration(registration, force)
        await update_registration_message(cog, registration)
        await send_permission_commands(interaction, citizen)


async def deny_registration(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        await require_mod(interaction, "deny")
        registration = await registration_from_thread(interaction)
        await cog.service.reject_registration(registration)
        await update_registration_message(cog, registration)
        await interaction.edit_original_response(content=f"Denied `{registration.in_game_name}`.")
