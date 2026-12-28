import time
from typing import Any

import discord

from libs.discord_utils.messages import respond
from libs.encoding import format_duration
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from taskboards.actions import can_manage, can_mark_done, mark_tasks
from taskboards.helpers import MAX_TASKS
from taskboards.models import BoardTask, TaskBoard, TaskState
from taskboards.ui.board_panel import manager_mentions

PANEL_TIMEOUT_SECONDS = 15 * 60
STATE_EMOJI = {TaskState.DONE: "✅", TaskState.DUE: "⏰", TaskState.WAITING: "⏳"}


async def open_manage_panel(interaction: discord.Interaction, board_id: int) -> None:
    async with try_accept(interaction, defer=False) as should_process:
        if not should_process:
            return

        board = await TaskBoard.get_or_none(id=board_id)
        if board is None:
            raise BadRequestException("This board no longer exists.")

        if not can_mark_done(interaction, board):
            who = manager_mentions(board) or "admins"
            await respond(
                interaction,
                content=f"Only {who} can manage this board.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return

        await respond(interaction, **await manage_panel(board, manager=can_manage(interaction, board)))


async def manage_panel(board: TaskBoard, note: str | None = None, *, manager: bool = True) -> dict[str, Any]:
    """The private panel. Those who aren't managers can only mark open tasks done."""
    tasks = [task for task in await board.ordered_tasks() if manager or not task.completed]
    lines = [f"### ⚙️ {board.title}"]
    if tasks:
        lines.append(f"Pick one or more tasks, then mark them {'done or due' if manager else 'done'}.")
    elif not manager:
        lines.append("There are no open tasks on this board.")
    else:
        lines.append("This board has no tasks yet. Admins can add them with **Configure**.")
    if note:
        lines.append(f"-# {note}")
    return {"content": "\n".join(lines), "view": ManageView(board, tasks, manager), "embed": None}


class ManageView(discord.ui.View):
    def __init__(self, board: TaskBoard, tasks: list[BoardTask], manager: bool):
        super().__init__(timeout=PANEL_TIMEOUT_SECONDS)
        self.board_id = board.id
        self.selected: list[int] = []

        # Completed one-off tasks are listed last, so that marking them due can undo a mistake.
        tasks = sorted(tasks, key=lambda task: task.completed)[:MAX_TASKS]
        if tasks:
            self.task_select = TaskSelect(tasks)
            self.add_item(self.task_select)
            self.add_item(MarkButton(TaskState.DONE, row=1))
            if manager:
                self.add_item(MarkButton(TaskState.DUE, row=1))
        if manager:
            self.add_item(ConfigureButton(row=1))
            self.add_item(AppearanceButton(row=1))


class TaskSelect(discord.ui.Select["ManageView"]):
    def __init__(self, tasks: list[BoardTask]):
        now = int(time.time())
        super().__init__(
            placeholder="Choose tasks",
            min_values=1,
            max_values=len(tasks),
            options=[
                discord.SelectOption(
                    label=task.name,
                    value=str(task.id),
                    description=_state_text(task, now),
                    emoji=STATE_EMOJI[task.state(now)],
                )
                for task in tasks
            ],
            row=0,
        )

    async def callback(self, interaction: discord.Interaction) -> None:
        # Only remember the choice; the buttons act on it.
        self.view.selected = [int(value) for value in self.values]
        for option in self.options:
            option.default = option.value in self.values
        await interaction.response.defer()


class MarkButton(discord.ui.Button["ManageView"]):
    def __init__(self, state: TaskState, row: int):
        done = state == TaskState.DONE
        super().__init__(
            label="Mark done" if done else "Mark due",
            emoji="✅" if done else "⏰",
            style=discord.ButtonStyle.success if done else discord.ButtonStyle.secondary,
            row=row,
        )
        self.state = state

    async def callback(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            board = await TaskBoard.get_or_none(id=self.view.board_id)
            if board is None:
                raise BadRequestException("This board no longer exists.")
            manager = can_manage(interaction, board)
            allowed = can_mark_done(interaction, board) if self.state == TaskState.DONE else manager
            if not allowed:
                raise BadRequestException("You can no longer manage this board.")
            if not self.view.selected:
                raise BadRequestException("Pick one or more tasks first.")

            tasks = await BoardTask.filter(board_id=board.id, id__in=self.view.selected).order_by("position", "id")
            if not tasks:
                raise BadRequestException("Those tasks were removed from the board.")

            await mark_tasks(board, tasks, self.state, interaction.user)
            names = ", ".join(f"**{task.name}**" for task in tasks)
            note = f"Marked {self.state}: {names}"
            await interaction.response.edit_message(**await manage_panel(board, note=note, manager=manager))


class ConfigureButton(discord.ui.Button["ManageView"]):
    def __init__(self, row: int):
        super().__init__(label="Configure", emoji="🛠️", style=discord.ButtonStyle.secondary, row=row)

    async def callback(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            from taskboards.ui.configure_modal import ConfigureBoardModal, require_admin

            require_admin(interaction)
            board = await TaskBoard.get_or_none(id=self.view.board_id)
            if board is None:
                raise BadRequestException("This board no longer exists.")
            await interaction.response.send_modal(ConfigureBoardModal(board, await board.ordered_tasks()))


class AppearanceButton(discord.ui.Button["ManageView"]):
    def __init__(self, row: int):
        super().__init__(label="Options", emoji="🎨", style=discord.ButtonStyle.secondary, row=row)

    async def callback(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            from taskboards.ui.appearance_modal import AppearanceModal
            from taskboards.ui.configure_modal import require_admin

            require_admin(interaction)
            board = await TaskBoard.get_or_none(id=self.view.board_id)
            if board is None:
                raise BadRequestException("This board no longer exists.")
            await interaction.response.send_modal(AppearanceModal(board))


def _state_text(task: BoardTask, now: int) -> str:
    if task.completed:
        return "Done · will be deleted"
    every = "once" if task.one_off else f"every {format_duration(task.interval)}"
    if task.state(now) == TaskState.WAITING:
        return f"Waiting · due in {format_duration(max(task.due_at - now, 60))} · {every}"
    if task.state(now) == TaskState.DONE:
        return f"Done · due in {format_duration(max(task.due_at - now, 60))} · {every}"
    if task.due_at is None:
        return f"Due · {every}"
    return f"Due for {format_duration(max(now - task.due_at, 60))} · {every}"
