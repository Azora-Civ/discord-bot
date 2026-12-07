import asyncio
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

import globals
from registration import config_actions
from registration.commands import decisions
from registration.commands import recruiter as recruiter_command
from registration.helpers import refresh_active_registration_posts
from registration.listeners import registration_changed  # noqa: F401  registers post_save signal
from registration.listeners.snitch_hit import handle_registration_snitch
from registration.ui.citizen_application_panel import RegistrationResponseView
from registration.ui.recruiter_select_panel import RegistrationRecruiterView
from registration.ui.registrator_panel import RegistrationView

if TYPE_CHECKING:
    from main import RoyalSteward


class RegistrationCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot

    async def cog_load(self) -> None:
        self._refresh_task = asyncio.create_task(self._refresh_posts_when_ready())

    async def _refresh_posts_when_ready(self) -> None:
        await self.bot.wait_until_ready()
        await refresh_active_registration_posts()

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        await handle_registration_snitch(message)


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




    bot.tree.add_command(root_group, guild=globals.guild)
