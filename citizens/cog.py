import logging
import re
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

import globals
from citizens.commands import citizenship, listing, management
from citizens.commands import stats as stats_command
from citizens.decay import record_activity, run_decay
from citizens.listeners import citizen_changed  # noqa: F401  registers pre_save/post_delete signals
from citizens.models import Citizen
from libs.discord_utils.users import is_kira

if TYPE_CHECKING:
    from main import RoyalSteward

log = logging.getLogger(__name__)
DECAY_CHECK_HOURS = 1
SNITCH_HIT_REGEX = re.compile(r"`\[[^\]]+\]`\s+\*\*(.+?)\*\*\s+is at\s+.+")


class CitizensCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not is_kira(message.author):
            return

        match = SNITCH_HIT_REGEX.search(message.content)
        if match:
            citizen = await Citizen.get_or_none(in_game_name=match.group(1))
            if citizen is not None:
                await record_activity(citizen)

    @tasks.loop(hours=DECAY_CHECK_HOURS)
    async def decay(self) -> None:
        try:
            changed = await run_decay()
            if changed:
                log.info("Citizenship decay changed %d citizen(s)", changed)
        except Exception:  # keep the loop alive; it retries next tick
            log.exception("Citizenship decay failed")

    @decay.before_loop
    async def before_decay(self) -> None:
        await self.bot.wait_until_ready()

    async def cog_load(self) -> None:
        self.decay.start()

    def cog_unload(self) -> None:
        self.decay.cancel()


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

    root_group.command(
        name="set-citizenship",
        description="[MOD] Change someone's citizenship, optionally locking it.",
    )(citizenship.set_citizenship)

    root_group.command(
        name="lock",
        description="[MOD] Stop activity decay from changing someone's citizenship.",
    )(citizenship.lock_citizenship)

    root_group.command(
        name="unlock",
        description="[MOD] Let activity decay change someone's citizenship again.",
    )(citizenship.unlock_citizenship)


    bot.tree.add_command(root_group, guild=globals.guild)