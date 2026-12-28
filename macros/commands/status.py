import discord

from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from macros.access import is_macros_mod
from macros.manager import manager
from macros.models import MacroKey
from macros.ui.status import status_panel


async def status(interaction: discord.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return
        if not is_macros_mod(interaction):
            raise BadRequestException("Only macros mods can see this.")
        await manager.delete_expired()
        keys = await MacroKey.all().order_by("-last_used").prefetch_related("citizen")
        await respond(interaction, **status_panel(keys))
