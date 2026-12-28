from typing import TYPE_CHECKING

from discord import app_commands
from discord.ext import commands, tasks

import globals
from taskboards import refresh
from taskboards.commands.add import add_one_off
from taskboards.commands.delete import delete_board
from taskboards.commands.mark import mark_task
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

    # Visible to everyone, as Discord can't hide single subcommands: a board's managers need add and mark.
    # Each command checks who may use it.
    root_group = app_commands.Group(
        name="taskboard",
        description="Live boards of repeating and one-off tasks.",
    )

    root_group.command(
        name="post",
        description="[ADMIN] Post a new task board here, or move an existing one here.",
    )(post_board)

    root_group.command(
        name="delete",
        description="[ADMIN] Delete a task board and its tasks.",
    )(delete_board)

    root_group.command(
        name="add",
        description="Add a one-off task to a task board in this channel or thread.",
    )(add_one_off)

    root_group.command(
        name="mark",
        description="Mark a task as done, from the task boards in this channel or thread.",
    )(mark_task)

    bot.tree.add_command(root_group, guild=globals.guild)
