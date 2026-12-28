import discord
from discord import app_commands

from citizens.autocomplete import ign_autocomplete
from citizens.helpers import CITIZENSHIP_CHOICES
from citizens.models import Citizen, Citizenship
from citizens.ui.citizen import citizen_panel
from libs.discord_utils.formatting import citizen_label
from libs.discord_utils.messages import respond
from libs.discord_utils.users import is_citizen_mod
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.log_channel import report


@app_commands.choices(citizenship=CITIZENSHIP_CHOICES)
@app_commands.describe(
    ign="In-game name for the new citizen/resident.",
    citizenship="Citizenship type to assign.",
    user="Optional Discord user to link.",
)
async def add_citizen(
    interaction: discord.Interaction,
    ign: str,
    citizenship: str,
    user: discord.Member | None = None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        if not await is_citizen_mod(interaction):
            raise BadRequestException("You are not permitted to add citizens.")

        citizen = Citizen(
            in_game_name=ign,
            user_id=user.id if user is not None else None,
            citizenship=Citizenship(citizenship),
        )
        await citizen.save()
        report(
            "Citizen added",
            f"{citizen_label(citizen, with_name=True)} as **{citizen.citizenship.display_name}**.",
            actor=interaction.user,
        )

        await respond(
            interaction,
            edit_original=True,
            ephemeral=False,

            content=f"Added `{citizen.in_game_name}`.",
            **await citizen_panel(
                interaction,
                citizen
            )
        )

@app_commands.describe(
    user="Discord user of the citizen. Leave everything empty for yourself.",
    ign="In-game name of the citizen.",
    public="Show it to everyone in this channel, without the creative and macros access.",
)
@app_commands.autocomplete(ign=ign_autocomplete)
async def view_citizen(
    interaction: discord.Interaction,
    user: discord.Member | None = None,
    ign: str | None = None,
    public: bool = False,
) -> None:
    async with try_accept(interaction, ephemeral=not public) as should_process:
        if not should_process:
            return

        if user is None and ign is None:
            user = interaction.user

        citizen = None
        if ign is not None:
            citizen = await Citizen.get_or_none(in_game_name=ign)
        elif user is not None:
            citizen = await Citizen.get_or_none(user_id=user.id)

        if citizen is None:
            raise BadRequestException("Citizen not found.")

        await respond(
            interaction,
            edit_original=True,
            ephemeral=not public,

            **await citizen_panel(
                interaction,
                citizen,
                details=True,
                public=public,
            )
        )
