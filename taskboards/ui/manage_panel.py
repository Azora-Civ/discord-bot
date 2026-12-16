import time
from typing import Any

import discord

from libs.discord_utils.messages import respond
from libs.discord_utils.users import has_role_or_admin
from libs.encoding import format_duration
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.log_channel import report
from taskboards.models import BoardTask, TaskBoard, TaskState
from taskboards.ui.board_panel import manager_mentions

PANEL_TIMEOUT_SECONDS = 15 * 60


def can_manage(interaction: discord.Interaction, board: TaskBoard) -> bool:
    return has_role_or_admin(interaction, board.manager_role_ids)


async def open_manage_panel(interaction: discord.Interaction, board_id: int) -> None:
    async with try_accept(interaction, defer=False) as should_process:
        if not should_process:
            return

        board = await TaskBoard.get_or_none(id=board_id)
        if board is None:
            raise BadRequestException("This board no longer exists.")

        if not can_manage(interaction, board):
            who = manager_mentions(board) or "admins"
            await respond(
                interaction,
                content=f"Only {who} can manage this board.",
                allowed_mentions=discord.AllowedMentions.none(),
            )
            return

        await respond(interaction, **await manage_panel(board))


async def manage_panel(board: TaskBoard, note: str | None = None) -> dict[str, Any]:
    tasks = await board.ordered_tasks()
    lines = [f"### ⚙️ {board.title}"]
    if tasks:
        lines.append("Pick one or more tasks, then mark them done or due.")
    else:
        lines.append("This board has no tasks yet. Admins can add them with **Configure**.")
    if note:
        lines.append(f"-# {note}")
    return {"content": "\n".join(lines), "view": ManageView(board, tasks), "embed": None}


class ManageView(discord.ui.View):
    def __init__(self, board: TaskBoard, tasks: list[BoardTask]):
        super().__init__(timeout=PANEL_TIMEOUT_SECONDS)
        self.board_id = board.id
        self.selected: list[int] = []

        if tasks:
            self.task_select = TaskSelect(tasks)
            self.add_item(self.task_select)
            self.add_item(MarkButton(TaskState.DONE, row=1))
            self.add_item(MarkButton(TaskState.DUE, row=1))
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
                    emoji="✅" if task.state(now) == TaskState.DONE else "⏰",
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
            if not can_manage(interaction, board):
                raise BadRequestException("You can no longer manage this board.")
            if not self.view.selected:
                raise BadRequestException("Pick one or more tasks first.")

            tasks = await BoardTask.filter(board_id=board.id, id__in=self.view.selected).order_by("position", "id")
            if not tasks:
                raise BadRequestException("Those tasks were removed from the board.")

            for task in tasks:
                if self.state == TaskState.DONE:
                    task.mark_done(interaction.user.id)
                else:
                    task.mark_due()
                await task.save()

            names = ", ".join(f"**{task.name}**" for task in tasks)
            report(f"Task board: {board.title}", f"Marked {self.state}: {names}", actor=interaction.user)

            from taskboards.refresh import refresh_board

            await refresh_board(board)
            await interaction.response.edit_message(**await manage_panel(board, note=f"Marked {self.state}: {names}"))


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
        super().__init__(label="Appearance", emoji="🎨", style=discord.ButtonStyle.secondary, row=row)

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
    every = f"every {format_duration(task.interval)}"
    if task.state(now) == TaskState.DONE:
        return f"Done · due in {format_duration(max(task.due_at - now, 60))} · {every}"
    if task.due_at is None:
        return f"Due · {every}"
    return f"Due for {format_duration(max(now - task.due_at, 60))} · {every}"
