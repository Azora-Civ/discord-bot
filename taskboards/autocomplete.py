from collections import Counter

import discord
from discord import app_commands

from libs.autocomplete import MAX_CHOICES
from libs.exceptions import BadRequestException
from taskboards.actions import can_manage, can_mark_done
from taskboards.models import BoardTask, TaskBoard, TaskState

TASK_VALUE_PREFIX = "task:"
MAX_CHOICE_LENGTH = 100


async def board_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    if not interaction.permissions.administrator:
        return []  # everyone sees the commands, but only admins can use those that take a board
    current = current.casefold().lstrip("#")
    boards = [
        board
        for board in await TaskBoard.all()
        if not current or current in board.title.casefold() or current == str(board.id)
    ]
    return [app_commands.Choice(name=board.display_name[:100], value=str(board.id)) for board in boards][:MAX_CHOICES]


async def board_from_option(value: str) -> TaskBoard:
    """The board an autocompleted option names: its id, `#id`, or its exact title."""
    value = value.strip()
    board = None
    if value.lstrip("#").isdigit():
        board = await TaskBoard.get_or_none(id=int(value.lstrip("#")))
    if board is None:
        board = await TaskBoard.filter(title__iexact=value).first()
    if board is None:
        raise BadRequestException(f"No task board `{value}`. Pick one from the list.")
    return board


async def _managed_boards(interaction: discord.Interaction) -> list[TaskBoard]:
    boards = await TaskBoard.filter(channel_id=interaction.channel_id)
    return [board for board in boards if can_manage(interaction, board)]


async def managed_board_autocomplete(
    interaction: discord.Interaction, current: str
) -> list[app_commands.Choice[str]]:
    """The boards in this channel or thread that the user manages."""
    current = current.casefold().strip()
    return [
        app_commands.Choice(name=shorten(board.display_name, MAX_CHOICE_LENGTH), value=str(board.id))
        for board in await _managed_boards(interaction)
        if current in board.display_name.casefold()
    ][:MAX_CHOICES]


async def managed_board_from_option(interaction: discord.Interaction, value: str | None) -> TaskBoard:
    """The chosen board, or the only one here."""
    boards = await _managed_boards(interaction)
    if not boards:
        raise BadRequestException("There is no task board that you can manage in this channel or thread.")
    if value is None:
        if len(boards) > 1:
            raise BadRequestException("There are several task boards here. Choose one with the `board` option.")
        return boards[0]

    typed = value.strip().casefold()
    for board in boards:
        if typed in (str(board.id), board.display_name.casefold(), board.title.casefold()):
            return board
    raise BadRequestException("You can't manage that board here. Pick one from the list.")


async def _open_tasks(interaction: discord.Interaction) -> list[BoardTask]:
    """What the user can mark done on the boards in this channel or thread, due tasks first."""
    tasks = []
    for board in await TaskBoard.filter(channel_id=interaction.channel_id):
        if not can_mark_done(interaction, board):
            continue
        for task in await board.ordered_tasks():
            if not task.completed:
                task.board = board
                tasks.append(task)
    return sorted(tasks, key=lambda task: task.state() != TaskState.DUE)


def task_labels(tasks: list[BoardTask]) -> list[str]:
    """The task's name, with its board's title when several boards have a task of that name."""
    names = Counter(task.name.casefold() for task in tasks)
    titled = Counter((task.name.casefold(), task.board.title.casefold()) for task in tasks)
    labels = []
    for task in tasks:
        if names[task.name.casefold()] == 1:
            labels.append(task.name)
            continue
        same_title = titled[task.name.casefold(), task.board.title.casefold()] > 1
        title = shorten(task.board.display_name if same_title else task.board.title, MAX_CHOICE_LENGTH // 2)
        labels.append(f"{shorten(task.name, MAX_CHOICE_LENGTH - len(title) - 3)} ({title})")
    return labels


def shorten(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


async def task_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    current = current.casefold().strip()
    tasks = await _open_tasks(interaction)
    return [
        app_commands.Choice(name=label, value=f"{TASK_VALUE_PREFIX}{task.id}")
        for task, label in zip(tasks, task_labels(tasks), strict=True)
        if current in label.casefold()
    ][:MAX_CHOICES]


async def task_from_option(interaction: discord.Interaction, value: str) -> BoardTask:
    """The task an autocompleted option names, or one typed by hand."""
    tasks = await _open_tasks(interaction)
    if not tasks:
        raise BadRequestException("There are no open tasks that you can mark in this channel or thread.")

    typed = value.strip().casefold()
    for task, label in zip(tasks, task_labels(tasks), strict=True):
        if typed in (f"{TASK_VALUE_PREFIX}{task.id}", label.casefold()):
            return task
    if any(typed == task.name.casefold() for task in tasks):
        raise BadRequestException("Several boards here have that task. Pick one from the list.")
    raise BadRequestException("That task isn't open on a board here. Pick one from the list.")
