import logging
import re

import discord
from discord import app_commands
from discord.ext import commands

import config as cfg
from citizens.autocomplete import ign_autocomplete
from citizens.commands import listing, management
from citizens.commands import stats as stats_command
from citizens.models import Citizenship

log = logging.getLogger(__name__)
SNITCH_HIT_REGEX = re.compile(r"`\[[^\]]+\]`\s+\*\*(.+?)\*\*\s+is at\s+.+")


class CitizensCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.service = bot.citizen_service

    root_group = app_commands.Group(
        name="citizens",
        description="Commands for viewing and managing citizens.",
    )

    @root_group.command(
        name="list",
        description="List citizens, optionally filtering by in-game name.",
    )
    @app_commands.describe(
        ign="Only show citizens whose in-game name contains this text.",
        last_online_since="Oldest last-online age in days to include. Defaults to 10 years.",
        last_online_until="Newest last-online age in days to include. Use 30 to find citizens offline 30+ days.",
        has_discord="Only show citizens with or without a linked Discord user.",
    )
    @app_commands.autocomplete(ign=ign_autocomplete)
    async def list(
        self,
        interaction: discord.Interaction,
        ign: str | None = None,
        last_online_since: app_commands.Range[int, -1, 3650] = 3650,
        last_online_until: app_commands.Range[int, -1, 3650] = -1,
        has_discord: bool | None = None,
    ):
        await listing.list_citizens(
            self,
            interaction,
            ign=ign,
            last_online_since=last_online_since,
            last_online_until=last_online_until,
            has_discord=has_discord,
        )

    @root_group.command(
        name="add",
        description="[MOD] Add a citizen or resident without a registration.",
    )
    @app_commands.describe(
        ign="In-game name for the new citizen/resident.",
        citizenship="Citizenship type to assign.",
        user="Optional Discord user to link.",
    )
    async def add(
        self,
        interaction: discord.Interaction,
        ign: str,
        citizenship: Citizenship,
        user: discord.Member | None = None,
    ):
        await management.add_citizen(
            self,
            interaction,
            ign=ign,
            citizenship=citizenship,
            user=user,
        )

    @root_group.command(
        name="view",
        description="View one citizen by Discord user or in-game name.",
    )
    @app_commands.autocomplete(ign=ign_autocomplete)
    async def view(
        self,
        interaction: discord.Interaction,
        user: discord.Member | None = None,
        ign: str | None = None,
    ):
        await management.view_citizen(self, interaction, user=user, ign=ign)

    @root_group.command(
        name="stats",
        description="Show citizen totals and activity stats.",
    )
    async def stats(
        self,
        interaction: discord.Interaction,
        active_days: app_commands.Range[int, 1, 365] = 14,
    ):
        await stats_command.citizen_stats(self, interaction, active_days=active_days)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if message.author.id != cfg.KIRA_USER_ID:
            return

        match = SNITCH_HIT_REGEX.search(message.content)
        if match:
            ign = match.group(1)
            await self.service.hit_snitch(ign)


async def setup(bot: commands.Bot):
    await bot.add_cog(CitizensCog(bot), guild=cfg.GUILD)
