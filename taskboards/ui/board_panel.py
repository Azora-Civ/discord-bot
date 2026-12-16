import time
from typing import Any

import discord

import globals
from libs.discord_utils.formatting import relative_time
from libs.encoding import format_duration
from taskboards.models import BoardTask, TaskBoard, TaskState


async def board_message(board: TaskBoard) -> dict[str, Any]:
    tasks = await board.ordered_tasks()
    now = int(time.time())

    embed = discord.Embed(title=board.title, timestamp=discord.utils.utcnow())

    if not tasks:
        embed.description = "No tasks yet. A manager can add some with **⚙️ Manage → Configure**."
        embed.colour = discord.Colour.light_grey()
    else:
        for task in tasks:
            embed.add_field(name=task.name, value=_task_value(board, task, now), inline=True)
        all_done = all(task.state(now) == TaskState.DONE for task in tasks)
        embed.colour = discord.Colour.green() if all_done else discord.Colour.gold()

    embed.set_footer(text=_footer(board, tasks, now))

    view = discord.ui.View(timeout=None)
    view.add_item(ManageButton(board.id))
    return {"embed": embed, "view": view}


def _task_value(board: TaskBoard, task: BoardTask, now: int) -> str:
    every = f"every {format_duration(task.interval)}"
    if task.state(now) == TaskState.DONE:
        status = f"{board.done_label} · due {relative_time(task.due_at)}"
        return f"{status}\n-# {every}"

    status = board.due_label
    if task.due_at is not None:
        status += f" · {relative_time(task.due_at)}"
    return f"{status}\n-# {every}"


def _footer(board: TaskBoard, tasks: list[BoardTask], now: int) -> str:
    parts = [f"Managed by {manager_names(board)}"]
    if tasks:
        done = sum(task.state(now) == TaskState.DONE for task in tasks)
        parts.append(f"{done}/{len(tasks)} done")
    return " · ".join(parts)


def manager_names(board: TaskBoard) -> str:
    """Role names for plain text (footers can't render mentions)."""
    guild = globals.guild
    names = [role.name for role_id in board.manager_role_ids if (role := guild.get_role(role_id)) is not None]
    return ", ".join(names) if names else "admins"


def manager_mentions(board: TaskBoard) -> str:
    return " ".join(f"<@&{role_id}>" for role_id in board.manager_role_ids)


class ManageButton(discord.ui.DynamicItem[discord.ui.Button], template=r"taskboard:manage:(?P<board_id>\d+)"):
    """The one control under a board. Opens the private manage panel for managers and admins."""

    def __init__(self, board_id: int):
        super().__init__(
            discord.ui.Button(
                label="Manage",
                emoji="⚙️",
                style=discord.ButtonStyle.secondary,
                custom_id=f"taskboard:manage:{board_id}",
            )
        )
        self.board_id = board_id

    @classmethod
    async def from_custom_id(cls, interaction: discord.Interaction, item: discord.ui.Button, match):
        return cls(int(match["board_id"]))

    async def callback(self, interaction: discord.Interaction) -> None:
        from taskboards.ui.manage_panel import open_manage_panel

        await open_manage_panel(interaction, self.board_id)
