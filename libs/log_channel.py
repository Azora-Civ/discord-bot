"""Reports to the configurable logs channel (General -> Logs channel in /config).

`report()` only queues an embed: it never blocks, never raises and is safe to call before the bot is ready.
A background task sends the queue once the bot is ready, grouping bursts into one message. Warnings logged by
the bot's own code, and errors from anywhere, are forwarded too (see WarningForwarder).
"""

import asyncio
import logging
import traceback
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

import discord

from libs.discord_utils.messages import get_channel
from libs.general_settings import LOG_CHANNEL

if TYPE_CHECKING:
    from main import RoyalSteward

# Records from this module are never forwarded, so a failing send can't feed itself.
log = logging.getLogger(__name__)

MAX_PENDING = 200
EMBEDS_PER_MESSAGE = 10  # Discord's limits
MESSAGE_CHARACTER_LIMIT = 6000
BATCH_DELAY_SECONDS = 2
DESCRIPTION_LIMIT = 4000
REPO_DIR = Path(__file__).resolve().parents[1]

# Colours per kind of entry.
MOD_ACTION = discord.Colour.blurple()
AUTOMATIC = discord.Colour.teal()
REMOVAL = discord.Colour.red()
WARNING = discord.Colour.orange()
LIFECYCLE = discord.Colour.dark_grey()

_pending: deque[discord.Embed] = deque(maxlen=MAX_PENDING)
_wakeup: asyncio.Event | None = None
_loop: asyncio.AbstractEventLoop | None = None
_sender: asyncio.Task | None = None
_startup_reported = False


def report(
    title: str,
    description: str = "",
    *,
    actor: discord.abc.User | None = None,
    colour: discord.Colour = MOD_ACTION,
) -> None:
    """Queue an entry for the logs channel. `actor` is whoever caused it; leave it out for automatic changes."""
    if len(description) > DESCRIPTION_LIMIT:
        description = description[:DESCRIPTION_LIMIT] + "\n…"
    if actor is not None:  # not as the embed's author, which can't show a mention
        description = f"{description}\n-# By {actor.mention}".lstrip()

    embed = discord.Embed(
        title=title[:256],
        description=description or None,
        colour=colour,
        timestamp=datetime.now(UTC),
    )
    _enqueue(embed)


def lines_or_more(lines: list[str], limit: int = 40) -> str:
    """Join lines for a description, summarising the overflow."""
    shown = "\n".join(lines[:limit])
    if len(lines) > limit:
        shown += f"\n…and {len(lines) - limit} more"
    return shown


def _enqueue(embed: discord.Embed) -> None:
    _pending.append(embed)
    if _loop is not None and _wakeup is not None and not _loop.is_closed():
        _loop.call_soon_threadsafe(_wakeup.set)


# ===== Lifecycle =====
def start(bot: "RoyalSteward") -> None:
    """Start sending and forward warnings. Call once from setup_hook."""
    global _loop, _wakeup, _sender
    _loop = asyncio.get_running_loop()
    _wakeup = asyncio.Event()
    if _pending:
        _wakeup.set()
    _sender = asyncio.create_task(_send_loop(bot), name="log-channel-sender")
    logging.getLogger().addHandler(WarningForwarder())


async def report_startup() -> None:
    """Report that the bot is online, once per process (on_ready also fires after reconnects)."""
    global _startup_reported
    if _startup_reported:
        return
    _startup_reported = True

    version = await _git_version()
    report("Bot started", f"Running `{version}`." if version else "", colour=LIFECYCLE)


async def report_shutdown() -> None:
    """Report the shutdown and send everything still queued. Call before the Discord connection closes."""
    report("Bot shutting down", colour=LIFECYCLE)
    if _sender is not None:
        _sender.cancel()
    await _flush()


async def _git_version() -> str | None:
    try:
        process = await asyncio.create_subprocess_exec(
            "git", "log", "-1", "--format=%h %s",
            cwd=REPO_DIR,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=5)
    except (OSError, TimeoutError):
        return None
    if process.returncode != 0:
        return None
    return stdout.decode(errors="replace").strip() or None


# ===== Sending =====
async def _send_loop(bot: "RoyalSteward") -> None:
    await bot.wait_until_ready()
    while True:
        await _wakeup.wait()
        await asyncio.sleep(BATCH_DELAY_SECONDS)  # let a burst collect into one message
        _wakeup.clear()
        await _flush()


async def _flush() -> None:
    while _pending:
        # Discord allows 10 embeds and 6000 characters of embed text per message.
        batch = [_pending.popleft()]
        size = len(batch[0])
        while _pending and len(batch) < EMBEDS_PER_MESSAGE and size + len(_pending[0]) <= MESSAGE_CHARACTER_LIMIT:
            size += len(_pending[0])
            batch.append(_pending.popleft())
        await _send(batch)


async def _send(embeds: list[discord.Embed]) -> None:
    channel_id = LOG_CHANNEL.value
    if channel_id is None:
        return

    try:
        channel = await get_channel(channel_id)
        if not isinstance(channel, discord.abc.Messageable) or isinstance(channel, discord.ForumChannel):
            log.warning("Logs channel %s is missing or not a text channel or thread", channel_id)
            return
        await channel.send(embeds=embeds, allowed_mentions=discord.AllowedMentions.none())
    except Exception:  # the logs channel must never take anything else down
        log.exception("Could not send to the logs channel")


# ===== Warnings and errors =====
class WarningForwarder(logging.Handler):
    """Forwards log records to the logs channel:
    - errors from anywhere (the bot's own code and discord.py's "Ignoring exception in ..."), with a traceback;
    - warnings from the bot's own code only (library warnings such as rate limits are noise).
    """

    LIBRARY_PREFIXES = ("discord", "tortoise", "asyncio", "aiosqlite")
    TRACEBACK_CHARACTERS = 1500
    # Set on an exception once it is reported: try_accept logs an error and re-raises it, and discord.py then
    # logs the same exception again.
    REPORTED_FLAG = "_log_channel_reported"

    def __init__(self) -> None:
        super().__init__(level=logging.WARNING)

    def emit(self, record: logging.LogRecord) -> None:
        if record.name.startswith(__name__):
            return  # never forward the logs channel's own failures
        is_error = record.levelno >= logging.ERROR
        if not is_error and record.name.startswith(self.LIBRARY_PREFIXES):
            return

        try:
            error = record.exc_info[1] if record.exc_info else None
            if error is not None:
                if self._already_reported(error) or isinstance(error, discord.app_commands.CheckFailure):
                    return  # a duplicate, or a user lacking permissions: not a bot problem
                self._mark_reported(error)

            text = record.getMessage()
            if error is not None:
                text += f"\n{self._traceback(record)}" if is_error else f"\n`{type(error).__name__}: {error}`"
            report(
                "Error" if is_error else "Warning",
                f"{text}\n-# {record.name}",
                colour=REMOVAL if is_error else WARNING,
            )
        except Exception:
            self.handleError(record)

    def _traceback(self, record: logging.LogRecord) -> str:
        text = "".join(traceback.format_exception(*record.exc_info)).strip()
        if len(text) > self.TRACEBACK_CHARACTERS:
            text = "…" + text[-self.TRACEBACK_CHARACTERS:]  # the end names the actual failure
        return f"```py\n{text.replace('```', '`​``')}\n```"

    @classmethod
    def _chain(cls, error: BaseException) -> list[BaseException]:
        """The exception and everything it wraps (discord.py's CommandInvokeError keeps it in .original)."""
        seen: list[BaseException] = []
        while error is not None and error not in seen:
            seen.append(error)
            error = getattr(error, "original", None) or error.__cause__ or error.__context__
        return seen

    @classmethod
    def _already_reported(cls, error: BaseException) -> bool:
        return any(getattr(link, cls.REPORTED_FLAG, False) for link in cls._chain(error))

    @classmethod
    def _mark_reported(cls, error: BaseException) -> None:
        for link in cls._chain(error):
            try:
                setattr(link, cls.REPORTED_FLAG, True)
            except AttributeError:  # some built-in exceptions refuse new attributes
                pass
