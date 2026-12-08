import logging
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

import globals
from farms import config_actions
from farms.commands.leaderboard import farm_leaderboard
from farms.commands.set import set_farm
from farms.commands.view import view_farm
from farms.listeners.farm_update import handle_farm_event
from farms.listeners.live_leaderboard import refresh_live_leaderboard_if_month_changed
from farms.listeners.monthly_leaderboard import post_monthly_leaderboard_if_due
from farms.listeners.panel_refresh import refresh_panel_after_change
from farms.listeners.replace_mention import replace_mention

if TYPE_CHECKING:
    from main import RoyalSteward

log = logging.getLogger(__name__)

PANEL_REFRESH_SECONDS = 60
MONTHLY_CHECK_MINUTES = 15


class FarmTrackCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot

    async def cog_load(self) -> None:
        self.update_panel.start()
        self.monthly_leaderboard.start()

    def cog_unload(self) -> None:
        self.update_panel.cancel()
        self.monthly_leaderboard.cancel()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        await replace_mention(message)
        await handle_farm_event(message)

    @tasks.loop(seconds=PANEL_REFRESH_SECONDS)
    async def update_panel(self) -> None:
        await refresh_panel_after_change()

    @tasks.loop(minutes=MONTHLY_CHECK_MINUTES)
    async def monthly_leaderboard(self) -> None:
        try:
            await post_monthly_leaderboard_if_due()
        except Exception:  # keep the loop alive; it retries next tick
            log.exception("Failed to post monthly farm leaderboard")
        try:
            await refresh_live_leaderboard_if_month_changed()
        except Exception:
            log.exception("Failed to reset the live farm leaderboard")

    @update_panel.before_loop
    @monthly_leaderboard.before_loop
    async def before_loops(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: "RoyalSteward") -> None:
    await bot.add_cog(FarmTrackCog(bot), guild=globals.guild)
    config_actions.register()

    root_group = app_commands.Group(
        name="farms",
        description="Commands for tracking farms.",
    )

    root_group.command(
        name="set",
        description="[FARMERS MOD] Set or delete a farm. Passing only name deletes it.",
    )(set_farm)


    root_group.command(
        name="view",
        description="View a tracked farm.",
    )(view_farm)

    root_group.command(
        name="leaderboard",
        description="Show the top 20 players by farms finished recently.",
    )(farm_leaderboard)



    bot.tree.add_command(root_group, guild=globals.guild)
