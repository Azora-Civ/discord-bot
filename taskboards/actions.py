"""What managers do with tasks, shared by the manage panel and the commands."""

import time

import discord

from libs.discord_utils.users import has_role_or_admin
from libs.exceptions import BadRequestException
from libs.log_channel import report
from taskboards.helpers import MAX_TASKS, TaskSpec
from taskboards.models import BoardTask, TaskBoard, TaskState


def can_manage(interaction: discord.Interaction, board: TaskBoard) -> bool:
    return has_role_or_admin(interaction, board.manager_role_ids)


def can_mark_done(interaction: discord.Interaction, board: TaskBoard) -> bool:
    return board.open_marking or can_manage(interaction, board)


async def create_task(board: TaskBoard, spec: TaskSpec, position: int) -> BoardTask:
    now = int(time.time())
    return await BoardTask.create(
        board=board,
        name=spec.name,
        interval=spec.interval,
        delete_after=spec.delete_after,
        position=position,
        added_at=now,
        last_done_at=now if board.start_done and not spec.one_off else None,
        # Due from the start, so nobody needs a ping about it.
        alerted=spec.one_off and spec.interval == 0,
    )


async def add_task(board: TaskBoard, spec: TaskSpec, user: discord.abc.User) -> None:
    """Add one task at the end, and update the board."""
    tasks = await board.ordered_tasks()
    open_names = [task.name.casefold() for task in tasks if not task.completed]
    if spec.name.casefold() in open_names:
        raise BadRequestException(f"**{spec.name}** is already open on this board.")
    if len(open_names) >= MAX_TASKS:
        raise BadRequestException(f"A board holds at most {MAX_TASKS} open tasks.")

    await create_task(board, spec, position=max((task.position for task in tasks), default=-1) + 1)
    report(f"Task board: {board.title}", f"Added: **{spec.name}** {spec.summary}", actor=user)

    from taskboards.refresh import refresh_board

    await refresh_board(board)


async def mark_tasks(board: TaskBoard, tasks: list[BoardTask], state: TaskState, user: discord.abc.User) -> None:
    """Mark the tasks done or due, and update the board."""
    if state == TaskState.DUE:
        await _check_reopen(board, [task for task in tasks if task.completed])

    for task in tasks:
        if state == TaskState.DUE:
            task.mark_due()
        elif task.completed:
            continue  # keep who did it, and when it will be deleted
        else:
            task.mark_done(user.id)
        await task.save()

    names = ", ".join(f"**{task.name}**" for task in tasks)
    report(f"Task board: {board.title}", f"Marked {state}: {names}", actor=user)

    from taskboards.refresh import delete_expired, refresh_board

    await delete_expired(board)
    await refresh_board(board)


async def _check_reopen(board: TaskBoard, tasks: list[BoardTask]) -> None:
    """Completed one-off tasks don't count for the limit and may share a name with an open task; open ones can't."""
    names = [task.name.casefold() for task in await board.ordered_tasks() if not task.completed]
    for task in tasks:
        if task.name.casefold() in names:
            raise BadRequestException(f"Nothing was changed. **{task.name}** is already open on this board.")
        names.append(task.name.casefold())
    if tasks and len(names) > MAX_TASKS:
        raise BadRequestException(f"Nothing was changed. A board holds at most {MAX_TASKS} open tasks.")
