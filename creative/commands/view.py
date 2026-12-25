import discord

from creative.access import manager
from creative.models import CreativeAccess, Level
from creative.ui.access_list import access_list_panel
from creative.ui.info import info_panel
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept


async def list_access(interaction: discord.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return
        if await manager.level_of_user(interaction.user) < Level.MODERATOR:
            raise BadRequestException("Only creative moderators and admins can see this.")
        entries = await CreativeAccess.all().prefetch_related("citizen")
        await respond(interaction, **access_list_panel([(access, manager.level(access)) for access in entries]))


async def show_info(interaction: discord.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return
        user = interaction.user
        if await manager.level_of_user(user) < Level.SPECTATOR:
            raise BadRequestException("You do not have permission.")
        await respond(
            interaction,
            **info_panel(manager, await manager.creative_level(user), user.guild_permissions.administrator),
        )
