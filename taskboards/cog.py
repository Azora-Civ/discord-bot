from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

import globals
from taskboards import refresh
from taskboards.commands.delete import delete_board
from taskboards.commands.post import post_board
from taskboards.ui.board_panel import ManageButton

if TYPE_CHECKING:
    from main import RoyalSteward

REFRESH_SECONDS = 60


class TaskBoardCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot

    async def cog_load(self) -> None:
        self.update_boards.start()

    def cog_unload(self) -> None:
        self.update_boards.cancel()

    @tasks.loop(seconds=REFRESH_SECONDS)
    async def update_boards(self) -> None:
        await refresh.tick()

    @update_boards.before_loop
    async def before_update_boards(self) -> None:
        await self.bot.wait_until_ready()


async def setup(bot: "RoyalSteward") -> None:
    await bot.add_cog(TaskBoardCog(bot), guild=globals.guild)
    # Every board's Manage button, including those posted before a restart.
    bot.add_dynamic_items(ManageButton)

    root_group = app_commands.Group(
        name="taskboard",
        description="Live boards of tasks that come back after a set time.",
        default_permissions=discord.Permissions(administrator=True),
    )

    root_group.command(
        name="post",
        description="[ADMIN] Post a new task board here, or move an existing one here.",
    )(app_commands.checks.has_permissions(administrator=True)(post_board))

    root_group.command(
        name="delete",
        description="[ADMIN] Delete a task board and its tasks.",
    )(app_commands.checks.has_permissions(administrator=True)(delete_board))

    bot.tree.add_command(root_group, guild=globals.guild)
