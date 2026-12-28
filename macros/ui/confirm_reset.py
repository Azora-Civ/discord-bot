import discord

from libs.discord_utils.messages import respond
from libs.interactions import try_accept
from libs.log_channel import REMOVAL, report
from macros.access import is_macros_mod
from macros.manager import manager
from macros.models import MacroKey


async def confirm_reset_everyone(note: str) -> dict[str, object]:
    return {
        "content": f"Sign **everyone** out of the macros ({await MacroKey.all().count()} Minecraft instances)?\n"
        f"-# {note}",
        "view": ResetEveryoneView(),
    }


class ResetEveryoneView(discord.ui.View):
    def __init__(self) -> None:
        super().__init__(timeout=300)

    @discord.ui.button(label="Sign out everyone", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process or not is_macros_mod(interaction):
                return
            await interaction.response.defer()
            count = await manager.reset()
            report("Macros sign-ins reset", f"Everyone: {count} signed out.", actor=interaction.user, colour=REMOVAL)
            await respond(interaction, content=f"Signed everyone out ({count} Minecraft instances).", view=None)
