import discord

from citizens.helpers import citizenship_color
from citizens.models import Citizen, Citizenship
from citizens.ui.panels import citizen_panel
from citizens.ui.views import CitizenManagementView
from libs.discord import is_mod
from libs.exceptions import BadRequestException
from libs.interactions import try_accept


async def add_citizen(
    cog,
    interaction: discord.Interaction,
    *,
    ign: str,
    citizenship: Citizenship,
    user: discord.Member | None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        if not await is_mod(interaction):
            raise BadRequestException("You are not permitted to add citizens.")

        citizen = await cog.service.create_citizen(
            Citizen(
                in_game_name=ign,
                user_id=user.id if user is not None else None,
                citizenship=citizenship,
            ),
            source="citizen_added_directly",
        )
        await interaction.edit_original_response(
            content=f"Added `{citizen.in_game_name}`.",
            embed=citizen_panel(
                citizen,
                color=await citizenship_color(cog.bot, citizen.citizenship),
            ),
            view=CitizenManagementView(citizen),
        )


async def view_citizen(
    cog,
    interaction: discord.Interaction,
    *,
    user: discord.Member | None,
    ign: str | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        if user is None and ign is None:
            user = interaction.user

        citizen = await cog.service.get_citizen(user_id=user.id if user else None, ign=ign)
        msg = {
            "embed": citizen_panel(
                citizen,
                color=await citizenship_color(cog.bot, citizen.citizenship),
            )
        }
        if await is_mod(interaction):
            msg["view"] = CitizenManagementView(citizen)
        await interaction.edit_original_response(content=None, **msg)
