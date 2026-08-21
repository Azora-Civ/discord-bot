import asyncio
import logging
import os
import signal
from collections.abc import Iterator
from contextlib import contextmanager

import discord_utils
from discord_utils.ext import commands

from citizens.subscribers import register_event_subscribers
from config import DB_PATH, GUILD, TOKEN, GUILD_ID
from libs.container import ServiceContainer
from libs.database import Database
from setup_logging import setup_logging

import globals

setup_logging()
log = logging.getLogger(__name__)

SHUTDOWN_TIMEOUT_SECONDS = 30


class RoyalSteward(commands.Bot):
    # ===== Setup =====
    def __init__(self):
        intents = discord_utils.Intents.default()
        intents.message_content = True
        intents.members = True

        self.db = Database(DB_PATH)
        self.services = ServiceContainer.create(self.db)

        self.is_closing = False
        self._accepting_interactions = True
        self._active_interactions = 0
        self._interactions_idle = asyncio.Event()
        self._interactions_idle.set()

        super().__init__(
            command_prefix="!",
            intents=intents,
        )

    async def setup_hook(self) -> None:
        await self.db.connect()
        register_event_subscribers(self)
        await self.load_extension("citizens.cog")
        await self.load_extension("registration.cog")
        await self.load_extension("permissions.cog")
        await self.load_extension("tracks.cog")
        await self.load_extension("farms.cog")

        synced = await self.tree.sync(guild=GUILD)
        log.info(f"Logged in as {self.user}")
        log.info(f"Synced {len(synced)} command(s)")

    # ===== Secure Interaction =====
    @contextmanager
    def interaction_lease(self) -> Iterator[bool]:
        """
        Manage a counter of active interactions and an event for when none are active.
        """
        if not self._accepting_interactions:
            yield False
            return

        self._active_interactions += 1
        self._interactions_idle.clear()

        try:
            yield True
        finally:
            self._active_interactions -= 1
            if self._active_interactions == 0:
                self._interactions_idle.set()

    async def wait_for_interactions(self) -> None:
        if self._active_interactions == 0:
            return

        log.info("Waiting for %d active interaction(s) to finish...", self._active_interactions)

        try:
            await asyncio.wait_for(
                self._interactions_idle.wait(),
                timeout=SHUTDOWN_TIMEOUT_SECONDS,
            )
        except TimeoutError:
            log.warning(
                "Timed out waiting for %d interaction(s); forcing shutdown",
                self._active_interactions,
            )

    # ===== Closing =====
    async def close(self):
        if self.is_closing:
            return

        self.is_closing = True

        log.info("Initiating shutdown...")

        self._accepting_interactions = False

        # 1. Wait for active interactions
        await self.wait_for_interactions()

        # 2. Close database
        await self.db.close()

        # 3. Let discord_utils.py do its cleanup
        await super().close()
        log.info("Bot shutdown complete")


async def main():
    bot = RoyalSteward()
    globals.bot = bot
    globals.guild = await bot.fetch_guild(GUILD_ID)

    # Add OS signal handlers
    async def handle_signal(sig):
        log.info(f"Received signal {sig.name}")
        await bot.close()

    if os.name == "posix":  # Linux / macOS
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, lambda s=sig: asyncio.create_task(handle_signal(s)))

    try:
        async with bot:
            await bot.start(TOKEN)
    except asyncio.CancelledError:
        log.info("Shutdown requested via cancellation")
    except Exception:
        log.error("Unexpected error during bot runtime", exc_info=True)
    finally:
        log.info("Main loop exited")


if __name__ == "__main__":
    asyncio.run(main())
