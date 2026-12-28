import time
from typing import Any

import discord

import globals
from libs.discord_utils.formatting import relative_time
from libs.encoding import format_duration
from taskboards.models import BoardTask, TaskBoard, TaskState

EMBED_DESCRIPTION_LIMIT = 4096
EMBED_FIELD_LIMIT = 1024
MAX_EMBED_FIELDS = 25
WAITING_LABEL = "⏳ Waiting"


async def board_message(board: TaskBoard) -> dict[str, Any]:
    all_tasks = await board.ordered_tasks()
    tasks = [task for task in all_tasks if not task.completed]
    completed = _completed_lines(board, [task for task in all_tasks if task.completed])
    now = int(time.time())

    embed = discord.Embed(title=board.title, timestamp=discord.utils.utcnow())
    intro = (board.description or "").strip()

    if not all_tasks:
        empty = "No tasks yet. A manager can add some with **⚙️ Manage → Configure**."
        embed.description = "\n\n".join(filter(None, [intro, empty]))
        embed.colour = discord.Colour.light_grey()
    else:
        if board.compact:
            lines = "\n".join(_task_line(board, task, now) for task in tasks)
            embed.description = _fit("\n\n".join(filter(None, [intro, lines, completed])))
        else:
            # A full grid has no field left for the completed tasks.
            has_room = len(tasks) < MAX_EMBED_FIELDS
            embed.description = "\n\n".join(filter(None, [intro, None if has_room else completed])) or None
            for task in tasks:
                embed.add_field(name=task.name, value=_task_value(board, task, now), inline=True)
            if completed and has_room:
                embed.add_field(name="Completed", value=completed, inline=False)
        any_due = any(task.state(now) == TaskState.DUE for task in tasks)
        embed.colour = discord.Colour.gold() if any_due else discord.Colour.green()

    embed.set_footer(text=_footer(board, all_tasks, now))

    view = discord.ui.View(timeout=None)
    view.add_item(ManageButton(board.id))
    return {"embed": embed, "view": view}


def _completed_lines(board: TaskBoard, tasks: list[BoardTask]) -> str:
    """Finished one-off tasks in small grey text, newest first, as many as fit in an embed field."""
    lines: list[str] = []
    size = 0
    tasks = sorted(tasks, key=lambda task: task.last_done_at, reverse=True)
    for index, task in enumerate(tasks):
        parts = [f"{board.done_label} ~~{task.name}~~", relative_time(task.last_done_at)]
        if task.last_done_by is not None:
            parts.append(f"<@{task.last_done_by}>")
        line = f"-# {' · '.join(parts)}"
        if size + len(line) + 1 > EMBED_FIELD_LIMIT - 30:  # leaves room for the last line
            lines.append(f"-# …and {len(tasks) - index} more")
            break
        lines.append(line)
        size += len(line) + 1
    return "\n".join(lines)


def _status(board: TaskBoard, task: BoardTask, now: int) -> tuple[str, str | None]:
    """The state label, and when the task is (or was) due: `("✅ Done", "due in 3 days")`."""
    state = task.state(now)
    if state != TaskState.DUE:
        label = board.done_label if state == TaskState.DONE else WAITING_LABEL
        return label, f"due {relative_time(task.due_at)}"
    if task.due_at is not None:
        return board.due_label, relative_time(task.due_at)
    return board.due_label, None


def _interval(task: BoardTask) -> str:
    return "once" if task.one_off else f"every {format_duration(task.interval)}"


def _task_value(board: TaskBoard, task: BoardTask, now: int) -> str:
    """A grid cell: `✅ Done · due in 3 days`, with the interval in small text below."""
    value = " · ".join(filter(None, _status(board, task, now)))
    if board.show_interval:
        value += f"\n-# {_interval(task)}"
    return value


def _task_line(board: TaskBoard, task: BoardTask, now: int) -> str:
    """One line: `✅ Done **Cleaning Rails** · due in 3 days · every 1w`."""
    label, when = _status(board, task, now)
    parts = [f"{label} **{task.name}**", when]
    if board.show_interval:
        parts.append(_interval(task))
    return " · ".join(filter(None, parts))


def _fit(text: str) -> str:
    if len(text) <= EMBED_DESCRIPTION_LIMIT:
        return text
    return text[: EMBED_DESCRIPTION_LIMIT - 1] + "…"


def _footer(board: TaskBoard, tasks: list[BoardTask], now: int) -> str:
    parts = [f"Managed by {manager_names(board)}"]
    states = [task.state(now) for task in tasks]
    total = len(states) - states.count(TaskState.WAITING)
    if total:
        parts.append(f"{states.count(TaskState.DONE)}/{total} done")
    if tasks:
        parts.append("Finished something? /taskboard mark")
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
