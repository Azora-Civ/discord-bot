from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

import config as cfg
import globals
from farms.commands.view import view_farm
from farms.commands.panel import post_panel
from farms.commands.set import set_farm
from farms.commands.set_mod import set_farmers_mod
from farms.listeners.farm_update import handle_farm_event
from farms.listeners.panel_refresh import refresh_panel_after_change
from farms.listeners.replace_mention import replace_mention

if TYPE_CHECKING:
    from main import RoyalSteward

PANEL_REFRESH_SECONDS = 60


class FarmTrackCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot

    async def cog_load(self) -> None:
        self.update_panel.start()

    def cog_unload(self) -> None:
        self.update_panel.cancel()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        await replace_mention(message)
        await handle_farm_event(message)

    @tasks.loop(seconds=PANEL_REFRESH_SECONDS)
    async def update_panel(self) -> None:
        await refresh_panel_after_change()

    @update_panel.before_loop
    async def before_update_panel(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: "RoyalSteward") -> None:
    await bot.add_cog(FarmTrackCog(bot), guild=globals.guild)

    root_group = app_commands.Group(
        name="farms",
        description="Commands for tracking farms.",
    )

    root_group.command(
        name="set",
        description="[FARMERS MOD] Set or delete a farm. Passing only name deletes it.",
    )(set_farm)

    root_group.command(
        name="set_farmers_mod",
        description="[ADMIN] Set the role permitted to make farm changes.",
    )(set_farmers_mod)

    root_group.command(
        name="view",
        description="View a tracked farm.",
    )(view_farm)

    root_group.command(
        name="panel",
        description="[ADMIN] Create or replace the live farms panel in this channel.",
    )(post_panel)

    bot.tree.add_command(root_group, guild=globals.guild)
