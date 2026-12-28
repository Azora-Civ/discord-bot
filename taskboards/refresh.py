"""Keeps posted boards up to date and sends due alerts."""

import json
import logging
import time

import discord

import globals
from libs.discord_utils.messages import get_channel, get_message, send_to_updates_channel
from taskboards.models import BoardTask, TaskBoard, TaskState
from taskboards.ui.board_panel import board_message, manager_mentions

log = logging.getLogger(__name__)

# What each board message last showed, so the periodic loop only edits boards whose content changed.
_last_shown: dict[int, str] = {}

# How many messages to look back for the last one that is part of a conversation.
REPOST_LOOKBACK = 10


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
        current = await TaskBoard.get_or_none(id=board.id)
        if current is None:
            return
        if current.message_id != board.message_id:  # reposted since this board was loaded
            board.channel_id, board.message_id = current.channel_id, current.message_id
            await refresh_board(board, force=force)
            return
        log.warning("Message of task board %s is gone; repost it with /taskboard post", board.display_name)
        board.message_id = None
        await board.save(update_fields=["message_id"])
        _last_shown.pop(board.id, None)
        return

    await message.edit(**message_data)
    _last_shown[board.id] = signature


async def post_message(board: TaskBoard, channel: discord.abc.Messageable, *, silent: bool = False) -> discord.Message:
    """Post the board in the channel, and delete its previous message. In the same channel, it stays pinned."""
    old = None if board.message_id is None else await get_message(board.channel_id, board.message_id)

    message_data = await board_message(board)
    message = await channel.send(**message_data, silent=silent)
    board.channel_id, board.message_id = message.channel.id, message.id
    await board.save(update_fields=["channel_id", "message_id"])
    _last_shown[board.id] = _signature(message_data)

    if old is not None:
        if old.pinned and old.channel.id == message.channel.id:
            await _pin(board, message)
        try:
            await old.delete()
        except discord.NotFound:
            pass
    return message


async def _pin(board: TaskBoard, message: discord.Message) -> None:
    try:
        await message.pin()
        # Discord announces the pin in a message of its own, which would push the board up again.
        async for notice in message.channel.history(limit=5, after=message):
            if (
                notice.type == discord.MessageType.pins_add
                and notice.reference is not None
                and notice.reference.message_id == message.id
            ):
                await notice.delete()
    except discord.HTTPException as error:
        log.warning("Could not keep task board %s pinned after reposting it: %s", board.display_name, error)


async def repost_if_buried(board: TaskBoard) -> None:
    """Move the board below a conversation that has died down, if the board is set to do that."""
    if board.repost_after is None or board.message_id is None:
        return
    channel = await get_channel(board.channel_id)
    if not isinstance(channel, discord.abc.Messageable) or getattr(channel, "archived", False):
        return

    # Other boards don't count as conversation, or two boards in one channel would keep moving below each other.
    boards = set(await TaskBoard.filter(channel_id=board.channel_id).values_list("message_id", flat=True))
    # Known without a request: nothing was said since, or only just now.
    last_id = getattr(channel, "last_message_id", None)
    if last_id == board.message_id:
        return
    if last_id is not None and last_id not in boards and _age(last_id) < board.repost_after:
        return

    try:
        last_id = await _last_conversation_message(board, channel, boards)
        if last_id is not None and _age(last_id) >= board.repost_after:
            await post_message(board, channel, silent=True)
    except discord.Forbidden:
        # Would fail again every minute.
        board.repost_after = None
        await board.save(update_fields=["repost_after"])
        log.warning(
            "Turned off reposting of task board %s: I may not read or send messages in its channel", board.display_name
        )


async def _last_conversation_message(
    board: TaskBoard, channel: discord.abc.Messageable, board_messages: set[int]
) -> int | None:
    """The newest message below the board, or None. Boards don't count, and neither do pin notices, which moving a
    pinned board causes."""
    async for message in channel.history(limit=REPOST_LOOKBACK):
        if message.id <= board.message_id:
            return None
        if message.id not in board_messages and message.type != discord.MessageType.pins_add:
            return message.id
    return None


def _age(message_id: int) -> float:
    return time.time() - discord.utils.snowflake_time(message_id).timestamp()


async def delete_expired(board: TaskBoard) -> None:
    """Delete one-off tasks that have been done for long enough."""
    now = int(time.time())
    expired = [
        task.id
        for task in await BoardTask.filter(board_id=board.id, delete_after__isnull=False, last_done_at__isnull=False)
        if task.last_done_at + task.delete_after <= now
    ]
    if expired:
        await BoardTask.filter(id__in=expired).delete()


def forget(board_id: int) -> None:
    _last_shown.pop(board_id, None)


async def tick() -> None:
    """For the periodic loop. Never raises, so one broken board doesn't stop the others."""
    for board in await TaskBoard.all():
        try:
            await delete_expired(board)
        except Exception:
            log.exception("Failed to delete finished tasks of task board %s", board.display_name)
        try:
            await _send_due_alerts(board)
        except Exception:
            log.exception("Failed to send due alerts for task board %s", board.display_name)
        try:
            await refresh_board(board, force=False)
        except Exception:
            log.exception("Failed to refresh task board %s", board.display_name)
        try:
            await repost_if_buried(board)
        except Exception:
            log.exception("Failed to repost task board %s", board.display_name)


async def _send_due_alerts(board: TaskBoard) -> None:
    now = int(time.time())
    # Never-done repeating tasks have no due time, so a new board doesn't ping about everything at once.
    newly_due = [
        task
        for task in await BoardTask.filter(board_id=board.id, alerted=False)
        if task.due_at is not None and task.state(now) == TaskState.DUE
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
    due = "due" if any(task.one_off for task in tasks) else "due again"
    text = f"🔔 {names} {verb} {due} on **{board.title}**."
    if mentions := manager_mentions(board):
        text = f"{mentions} {text}"
    if board.repost_after is not None:
        text += f"\n<#{board.channel_id}>"  # a link to the message would break when the board is reposted
    elif board.message_id is not None:
        text += f"\nhttps://discord.com/channels/{globals.guild.id}/{board.channel_id}/{board.message_id}"
    return text
