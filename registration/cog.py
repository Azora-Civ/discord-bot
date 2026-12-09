import asyncio
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands, tasks

import globals
from libs.discord_utils.messages import get_channel
from registration import config_actions
from registration.commands import decisions
from registration.commands import recruiter as recruiter_command
from registration.commands.leaderboard import recruiting_leaderboard
from registration.helpers import (
    forget_registration_of_deleted_thread,
    handle_archived_registration_thread,
    refresh_active_registration_posts,
    registration_by_thread_id,
)
from registration.leaderboard import RECRUITING_LEADERBOARD
from registration.listeners import registration_changed  # noqa: F401  registers post_save signal
from registration.listeners.snitch_hit import handle_registration_snitch
from registration.ui.citizen_application_panel import RegistrationResponseView
from registration.ui.recruiter_select_panel import RegistrationRecruiterView
from registration.ui.registrator_panel import RegistrationView

if TYPE_CHECKING:
    from main import RoyalSteward

MONTHLY_CHECK_MINUTES = 15


class RegistrationCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot

    async def cog_load(self) -> None:
        self._refresh_task = asyncio.create_task(self._refresh_posts_when_ready())
        self.monthly_leaderboard.start()

    def cog_unload(self) -> None:
        self.monthly_leaderboard.cancel()

    @tasks.loop(minutes=MONTHLY_CHECK_MINUTES)
    async def monthly_leaderboard(self) -> None:
        await RECRUITING_LEADERBOARD.tick()

    @monthly_leaderboard.before_loop
    async def _before_monthly_leaderboard(self) -> None:
        await self.bot.wait_until_ready()

    async def _refresh_posts_when_ready(self) -> None:
        await self.bot.wait_until_ready()
        await refresh_active_registration_posts()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        await handle_registration_snitch(message)

    @commands.Cog.listener()
    async def on_raw_thread_update(self, payload: discord.RawThreadUpdateEvent) -> None:
        metadata = payload.data.get("thread_metadata") or {}
        if not metadata.get("archived"):
            return

        registration = await registration_by_thread_id(payload.thread_id)
        if registration is None:
            return

        # Raw events arrive before discord.py refreshes its cached thread, so take the archive time from the event.
        thread = await get_channel(payload.thread_id)
        if isinstance(thread, discord.Thread):
            archived_at = discord.utils.parse_time(metadata.get("archive_timestamp"))
            await handle_archived_registration_thread(registration, thread, archived_at)

    @commands.Cog.listener()
    async def on_raw_thread_delete(self, payload: discord.RawThreadDeleteEvent) -> None:
        registration = await registration_by_thread_id(payload.thread_id)
        if registration is not None:
            await forget_registration_of_deleted_thread(registration)


async def setup(bot: "RoyalSteward"):
    await bot.add_cog(RegistrationCog(bot), guild=globals.guild)
    config_actions.register()
    bot.add_view(RegistrationView())
    bot.add_view(RegistrationResponseView())
    bot.add_view(RegistrationRecruiterView())

    root_group = app_commands.Group(
        name="registration",
        description="Collection of commands used to configure citizen registration.",
    )


    root_group.command(
        name="approve",
        description="[MOD] Approve the registration in this thread.",
    )(decisions.approve_registration)

    root_group.command(
        name="deny",
        description="[MOD] Deny the registration in this thread.",
    )(decisions.deny_registration)

    root_group.command(
        name="set-recruiter",
        description="Set the recruiter for the registration in this thread.",
    )(recruiter_command.set_recruiter)

    root_group.command(
        name="leaderboard",
        description="Show the top 20 recruiters by accepted recruits recently.",
    )(recruiting_leaderboard)




    bot.tree.add_command(root_group, guild=globals.guild)
