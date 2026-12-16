"""Keeps posted boards up to date and sends due alerts."""

import json
import logging
import time

import discord

import globals
from libs.discord_utils.messages import get_message, send_to_updates_channel
from taskboards.models import BoardTask, TaskBoard, TaskState
from taskboards.ui.board_panel import board_message, manager_mentions

log = logging.getLogger(__name__)

# What each board message last showed, so the periodic loop only edits boards whose content changed.
_last_shown: dict[int, str] = {}


def _signature(message: dict) -> str:
    embed = message["embed"].to_dict()
    embed.pop("timestamp", None)
    return json.dumps(embed, sort_keys=True)


async def refresh_board(board: TaskBoard, *, force: bool = True) -> None:
    """Edit the board's message. Without force, skip it when nothing visible changed."""
    if board.message_id is None:
        return

    message_data = await board_message(board)
    signature = _signature(message_data)
    if not force and _last_shown.get(board.id) == signature:
        return

    message = await get_message(board.channel_id, board.message_id)
    if message is None:
        log.warning("Message of task board %s is gone; repost it with /taskboard post", board.display_name)
        board.message_id = None
        await board.save(update_fields=["message_id"])
        _last_shown.pop(board.id, None)
        return

    await message.edit(**message_data)
    _last_shown[board.id] = signature


def forget(board_id: int) -> None:
    _last_shown.pop(board_id, None)


async def tick() -> None:
    """For the periodic loop. Never raises, so one broken board doesn't stop the others."""
    for board in await TaskBoard.all():
        try:
            await _send_due_alerts(board)
        except Exception:
            log.exception("Failed to send due alerts for task board %s", board.display_name)
        try:
            await refresh_board(board, force=False)
        except Exception:
            log.exception("Failed to refresh task board %s", board.display_name)


async def _send_due_alerts(board: TaskBoard) -> None:
    now = int(time.time())
    # Never-done tasks have no due time, so a new board doesn't ping about everything at once.
    newly_due = [
        task
        for task in await BoardTask.filter(board_id=board.id, alerted=False, last_done_at__isnull=False)
        if task.state(now) == TaskState.DUE
    ]
    if not newly_due:
        return

    if board.alert_channel_id is not None:
        # Mark them alerted even when sending fails, or a broken channel would warn every minute.
        try:
            sent = await send_to_updates_channel(
                board.alert_channel_id,
                content=_alert_text(board, newly_due),
                allowed_mentions=discord.AllowedMentions(roles=True, users=False, everyone=False),
            )
        except discord.HTTPException:
            sent = False
        if not sent:
            log.warning("Due alerts channel of task board %s is not usable", board.display_name)

    await BoardTask.filter(id__in=[task.id for task in newly_due]).update(alerted=True)


def _alert_text(board: TaskBoard, tasks: list[BoardTask]) -> str:
    names = ", ".join(f"**{task.name}**" for task in tasks)
    verb = "is" if len(tasks) == 1 else "are"
    text = f"🔔 {names} {verb} due again on **{board.title}**."
    if mentions := manager_mentions(board):
        text = f"{mentions} {text}"
    if board.message_id is not None:
        text += f"\nhttps://discord.com/channels/{globals.guild.id}/{board.channel_id}/{board.message_id}"
    return text
