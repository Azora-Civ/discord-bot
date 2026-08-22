import discord
from discord import Member, app_commands

from citizens.autocomplete import ign_autocomplete
from citizens.models import Citizen
from libs.discord_utils.messages import respond
from libs.discord_utils.users import is_citizen_mod
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from permissions.autocomplete import namelayer_autocomplete
from permissions.ui.configured import configured_permissions_panel


@app_commands.describe(
    role="Only show permissions configured for this role.",
    user="Only show direct permissions for this user's linked IGN.",
    ign="Only show direct permissions for this IGN.",
    namelayer="Only show permissions configured for this namelayer.",
)
@app_commands.autocomplete(ign=ign_autocomplete, namelayer=namelayer_autocomplete)
async def list_config(
    interaction: discord.Interaction,
    *,
    role: discord.Role | None,
    user: Member | None,
    ign: str | None,
    namelayer: str | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if not await is_citizen_mod(interaction):
            raise BadRequestException("You are not permitted to list configured permissions.")

        if user is not None and ign is not None:
            raise BadRequestException("Pass either a user or an IGN, not both.")

        if user is not None:
            ign = await Citizen.get_ign_from_user(user) or ign

        msg = await configured_permissions_panel(
            role_filter=role,
            ign_filter=ign.strip() if ign else None,
            namelayer_filter=namelayer.strip() if namelayer else None,
        )
        await respond(
            interaction,

            **msg
        )