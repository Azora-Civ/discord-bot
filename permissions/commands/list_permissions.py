import discord
from discord import app_commands, Member

from citizens.autocomplete import ign_autocomplete
from citizens.models import Citizen
from discord_utils.formatting import citizen_mention
from discord_utils.messages import respond
from exceptions import BadRequestException
from interactions import try_accept
from permissions.autocomplete import namelayer_autocomplete
from permissions.helpers import namelayer_permission_panel, user_permission_panel


@app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.default_permissions(administrator=True)
async def list_permissions(
    cog,
    interaction: discord.Interaction,
    *,
    namelayer: str | None,
    user: Member | None,
    ign: str | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if not namelayer or not ign or not user:
            raise BadRequestException("Must pass either namelayer or ign or user")

        if namelayer is not None:
            msg = await namelayer_permission_panel(namelayer)
        else:
            citizen = await Citizen.get_from_identifiers(ign, user)
            ign = ign if citizen is None else citizen.in_game_name

            msg = await user_permission_panel(ign, await citizen_mention(citizen) or ign)

        await respond(
            interaction,

            **msg
        )


async def my_permissions(cog, interaction: discord.Interaction) -> None:
    list_permissions(cog, interaction, user=interaction.user)
