import discord

from citizens.models import Citizen
from libs.discord_utils.formatting import citizen_label
from libs.discord_utils.messages import respond
from libs.discord_utils.users import is_citizen_mod
from libs.interactions import try_accept
from libs.log_channel import REMOVAL, report


def confirm_remove_citizen(citizen: Citizen):
    return {
        "content": f"Remove citizen `{citizen.in_game_name}`?",
        "embed": None,
        "view": CitizenRemoveConfirmView(citizen),
    }


class CitizenRemoveConfirmView(discord.ui.View):
    def __init__(self, citizen: Citizen):
        super().__init__(timeout=300)
        self.citizen = citizen

    @discord.ui.button(
        label="Confirm Remove",
        emoji="🗑️",
        style=discord.ButtonStyle.danger,
    )
    async def confirm(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            if not await is_citizen_mod(interaction):
                return

            await self.citizen.delete()
            report(
                "Citizen removed",
                f"{citizen_label(self.citizen, with_name=True)}, was **{self.citizen.citizenship.display_name}**.",
                actor=interaction.user,
                colour=REMOVAL,
            )

            await respond(
                interaction,
                ephemeral=False,
                edit_original=True,

                content=f"Removed citizen `{self.citizen.in_game_name}`.",
                embed=None,
                view=None,
            )
