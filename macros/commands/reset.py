import discord
from discord import app_commands

from citizens.models import Citizen
from libs.discord_utils.formatting import citizen_label
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException, NotFoundException
from libs.interactions import try_accept
from libs.log_channel import REMOVAL, report
from macros.access import is_macros_mod
from macros.manager import manager
from macros.ui.confirm_reset import confirm_reset_everyone

AGAIN = "The macros sign in again by themselves on the next key press on CivMC, for whoever still has the role."


@app_commands.describe(
    user="[MACROS MOD] Sign out this person instead of yourself.",
    everyone="[MACROS MOD] Sign out everyone, for when you don't know whose key leaked.",
)
async def reset(
    interaction: discord.Interaction,
    user: discord.Member | None = None,
    everyone: bool = False,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return
        if user is not None and everyone:
            raise BadRequestException("Provide either `user` or `everyone`, and not both.")
        target = user or interaction.user
        if (everyone or target.id != interaction.user.id) and not is_macros_mod(interaction):
            raise BadRequestException("Only macros mods can sign out others.")

        if everyone:
            await respond(interaction, **await confirm_reset_everyone(AGAIN))
            return

        citizen = await Citizen.get_or_none(user_id=target.id)
        if citizen is None:
            raise NotFoundException("That user is not a citizen." if user else "You are not a citizen.")
        count = await manager.reset(citizen)
        if count:
            report("Macros sign-ins reset", f"{citizen_label(citizen)}: {count} signed out.",
                   actor=interaction.user, colour=REMOVAL)
        await respond(
            interaction,
            content=f"Signed `{citizen.in_game_name}` out of the macros ({count} Minecraft instances).\n-# {AGAIN}",
        )
