from datetime import UTC, datetime

import discord

from citizens.helpers import citizenship_color
from citizens.models import Citizen
from citizens.ui.citizen_details import add_details
from citizens.ui.citizen_edit_modal import CitizenEditModal
from citizens.ui.confirm_remove_citizen import confirm_remove_citizen
from libs.discord_utils.formatting import discord_mention, relative_time, time_value
from libs.discord_utils.messages import respond
from libs.discord_utils.users import is_citizen_mod
from libs.interactions import try_accept


async def citizen_panel(
    interaction, citizen: Citizen, *, details: bool = False, public: bool = False
) -> dict[str, object]:
    """`details` adds more about them, including access for who may see it, unless `public`."""
    color = await citizenship_color(citizen.citizenship)

    embed = discord.Embed(
        title=discord.utils.escape_markdown(citizen.in_game_name),
        color=color or discord.Color.gold(),
    )
    embed.add_field(name="Citizenship", value=citizen.citizenship.display_name, inline=True)
    embed.add_field(name="Discord", value=discord_mention(citizen.user_id) or "Unlinked", inline=True)
    embed.add_field(name="Joined", value=time_value(citizen.joined_at), inline=True)
    embed.add_field(name="Last Online", value=time_value(citizen.last_online), inline=True)
    if not details:
        embed.add_field(name="Recruitments", value=str(citizen.recruitments), inline=True)
    if citizen.lock_active(datetime.now(UTC)):
        until = citizen.citizenship_locked_until
        embed.add_field(
            name="Citizenship Locked",
            value="Permanently" if until is None else f"Until {relative_time(until)}",
            inline=True,
        )
    if details:
        await add_details(interaction, embed, citizen, public=public)
    if citizen.id is not None:
        embed.set_footer(text=f"Citizen ID: {citizen.id}")

    response = {
        "embed": embed
    }

    if await is_citizen_mod(interaction):
        response["view"] = CitizenManagementView(citizen)

    return response


class CitizenManagementView(discord.ui.View):
    def __init__(self, citizen: Citizen):
        super().__init__(timeout=300)
        self.citizen = citizen

    @discord.ui.button(
        label="Edit",
        emoji="✏️",
        style=discord.ButtonStyle.primary,
    )
    async def edit_citizen(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            if not await is_citizen_mod(interaction):
                return

            await interaction.response.send_modal(CitizenEditModal(self.citizen))

    @discord.ui.button(
        label="Remove",
        emoji="🗑️",
        style=discord.ButtonStyle.danger,
    )
    async def remove_citizen(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        async with try_accept(interaction, defer=False, ephemeral=True) as should_process:
            if not should_process:
                return

            if not await is_citizen_mod(interaction):
                return

            await respond(
                interaction,
                ephemeral=True,
                edit_original=True,

                **confirm_remove_citizen(self.citizen)
            )
