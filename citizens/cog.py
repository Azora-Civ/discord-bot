import logging
import re
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

import config as cfg
import globals
from citizens.commands import listing, management
from citizens.commands import stats as stats_command
from citizens.listeners import citizen_changed  # noqa: F401  registers pre_save/post_delete signals
from citizens.models import Citizen

if TYPE_CHECKING:
    from main import RoyalSteward

log = logging.getLogger(__name__)
SNITCH_HIT_REGEX = re.compile(r"`\[[^\]]+\]`\s+\*\*(.+?)\*\*\s+is at\s+.+")


class CitizensCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.id != cfg.KIRA_USER_ID:
            return

        match = SNITCH_HIT_REGEX.search(message.content)
        if match:
            ign = match.group(1)
            citizen = await Citizen.get_or_none(in_game_name=ign)
            if citizen is None:
                return
            citizen.last_online = datetime.now(UTC)
            await citizen.save(update_fields=["last_online"])


async def setup(bot: "RoyalSteward"):
    await bot.add_cog(CitizensCog(bot), guild=globals.guild)

    root_group = app_commands.Group(
        name="citizens",
        description="Commands for viewing and managing citizens.",
    )

    root_group.command(
        name="list",
        description="List citizens, optionally filtering by in-game name.",
    )(listing.list_citizens)

    root_group.command(
        name="add",
        description="[MOD] Add a citizen or resident without a registration.",
    )(management.add_citizen)

    root_group.command(
        name="view",
        description="View one citizen by Discord user or in-game name.",
    )(management.view_citizen)

    root_group.command(
        name="stats",
        description="Show citizen totals and activity stats.",
    )(stats_command.citizen_stats)


    bot.tree.add_command(root_group, guild=globals.guild)