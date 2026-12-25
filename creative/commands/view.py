import discord

from creative.access import manager
from creative.models import CreativeAccess, Level
from creative.ui.access_list import access_list_panel
from creative.ui.status import status_panel
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept


async def list_access(interaction: discord.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return
        await _require_moderator(interaction)
        entries = await CreativeAccess.all().prefetch_related("citizen")
        await respond(interaction, **access_list_panel([(access, manager.level(access)) for access in entries]))


async def show_status(interaction: discord.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return
        await _require_moderator(interaction)
        await respond(interaction, **status_panel(manager))


async def _require_moderator(interaction: discord.Interaction) -> None:
    if await manager.level_of_user(interaction.user) < Level.MODERATOR:
        raise BadRequestException("Only creative moderators and admins can see this.")
