import asyncio
import logging
import os
import signal
from collections.abc import Iterator
from contextlib import contextmanager

import discord
from discord.ext import commands

import globals
from config import DB_PATH, GUILD_ID, TOKEN
from creative.access import manager as creative_access
from libs import log_channel
from libs.database import Database
from libs.settings import load as load_settings_values
from macros.manager import manager as macros
from setup_logging import setup_logging

setup_logging()
log = logging.getLogger(__name__)

SHUTDOWN_TIMEOUT_SECONDS = 30

GUILD = discord.Object(id=GUILD_ID)

async def load_settings() -> None:
    # Declaring a setting registers it; import them in the order /config shows its sections.
    import citizens.settings  # noqa: F401
    import creative.settings  # noqa: F401
    import farms.settings  # noqa: F401
    import libs.general_settings  # noqa: F401
    import macros.settings  # noqa: F401
    import registration.settings  # noqa: F401

    await load_settings_values(section_order=("General", "Citizens", "Registration", "Farms", "Creative", "Macros"))


class RoyalSteward(commands.Bot):
    # ===== Setup =====
    def __init__(self):
        intents = discord.Intents.default()
        intents.message_content = True
        intents.members = True

        self.db = Database(DB_PATH)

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
        globals.guild = await self.fetch_guild(GUILD_ID)

        await self.db.connect()
        await load_settings()
        log_channel.start(self)

        await self.load_extension("citizens.cog")
        await self.load_extension("registration.cog")
        await self.load_extension("permissions.cog")
        await self.load_extension("tracks.cog")
        await self.load_extension("farms.cog")
        await self.load_extension("taskboards.cog")
        await self.load_extension("creative.cog")
        await self.load_extension("macros.cog")
        await self.load_extension("configuration.cog")

        synced = await self.tree.sync(guild=GUILD)
        log.info(f"Logged in as {self.user}")
        log.info(f"Synced {len(synced)} command(s)")

    async def on_ready(self) -> None:
        # fetch_guild returns a REST-only guild without member/role cache; swap in the gateway-backed one.
        globals.guild = self.get_guild(GUILD_ID) or globals.guild
        await log_channel.report_startup()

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

        # 2. Stop syncing with the creative server and the macros API, which need the database
        await creative_access.stop()
        await macros.stop()

        # 3. Report the shutdown while Discord is still connected
        await log_channel.report_shutdown()

        # 4. Close database
        await self.db.close()

        # 5. Let discord_utils.py do its cleanup
        await super().close()
        log.info("Bot shutdown complete")


async def main():
    bot = RoyalSteward()
    globals.bot = bot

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
