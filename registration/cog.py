import re
from typing import TYPE_CHECKING

import discord_utils
from discord_utils import app_commands
from discord_utils.ext import commands

import config as cfg
from registration.commands import configuration, decisions
from registration.commands import recruiter as recruiter_command
from registration.forum_posts import refresh_active_registration_posts
from registration.snitch import handle_registration_snitch
from registration.ui.views.recruiter import RegistrationRecruiterView
from registration.ui.views.registration import RegistrationView
from registration.ui.views.response import RegistrationResponseView

if TYPE_CHECKING:
    from main import RoyalSteward


class RegistrationCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot
        self.service = bot.services.registrations
        self.snitch_cache = False
        self.snitch_channel: int | None = None
        self.snitch_regex: re.Pattern[str] | None = None

    async def cog_load(self) -> None:
        self.bot.create_task(refresh_active_registration_posts(self), name="refresh_active_registration_posts")

    root_group = app_commands.Group(
        name="registration",
        description="Collection of commands used to configure citizen registration.",
    )

    edit_panel = root_group.command(
        name="edit-panel",
        description="[ADMIN] Edit the registration panel.",
    )(configuration.edit_panel)

    approve = root_group.command(
        name="approve",
        description="[MOD] Approve the registration in this thread.",
    )(decisions.approve_registration)

    deny = root_group.command(
        name="deny",
        description="[MOD] Deny the registration in this thread.",
    )(decisions.deny_registration)

    set_recruiter = root_group.command(
        name="set-recruiter",
        description="Set the recruiter for the registration in this thread.",
    )(recruiter_command.set_recruiter)

    panel = root_group.command(
        name="panel",
        description="[ADMIN] Setup the registration panel here.",
    )(configuration.post_panel)

    set_registration_snitch = root_group.command(
        name="set-snitch",
        description="[ADMIN] Setup the snitch to listen for and where to listen.",
    )(configuration.set_registration_snitch)

    set_duchies = root_group.command(
        name="set-duchies",
        description="[ADMIN] Setup the duchies to consider for registration.",
    )(configuration.set_duchies)

    @commands.Cog.listener()
    async def on_message(self, message: discord_utils.Message):
        await handle_registration_snitch(self, message)


async def setup(bot: "RoyalSteward"):
    await bot.add_cog(RegistrationCog(bot), guild=cfg.GUILD)
    bot.add_view(RegistrationView())
    bot.add_view(RegistrationResponseView())
    bot.add_view(RegistrationRecruiterView())
