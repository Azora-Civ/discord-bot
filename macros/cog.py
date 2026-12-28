from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

import globals
from macros.commands.reset import reset
from macros.commands.status import status
from macros.manager import manager
from macros.settings import API_ENABLED

if TYPE_CHECKING:
    from main import RoyalSteward


class MacrosCog(commands.Cog):
    async def cog_load(self) -> None:
        API_ENABLED.on_change = manager.setting_changed
        await manager.start()
        self.clean_up.start()

    async def cog_unload(self) -> None:
        self.clean_up.cancel()
        await manager.stop()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        await manager.handle_message(message)

    @tasks.loop(hours=24)
    async def clean_up(self) -> None:
        await manager.delete_expired()


async def setup(bot: "RoyalSteward") -> None:
    await bot.add_cog(MacrosCog(), guild=globals.guild)

    root_group = app_commands.Group(
        name="macros",
        description="Commands for access to Azora's macros.",
    )

    root_group.command(
        name="reset",
        description="Sign yourself out of the macros everywhere. [MACROS MOD] Or someone else, or everyone.",
    )(reset)

    root_group.command(
        name="status",
        description="[MACROS MOD] Show the current macros versions and who is signed in.",
    )(status)

    bot.tree.add_command(root_group, guild=globals.guild)
