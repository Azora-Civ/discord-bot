import re
from typing import TYPE_CHECKING

import discord_utils
from discord_utils import app_commands
from discord_utils.ext import commands

import config as cfg
from citizens.autocomplete import ign_autocomplete
from libs.events import RegistrationChangedEvent
from libs.exceptions import BadStateException
from registration.actions import registration_from_thread, require_mod, send_permission_commands
from registration.commands import configuration, decisions
from registration.commands import recruiter as recruiter_command
from registration.forum_posts import refresh_active_registration_posts, update_registration_message
from registration.models import Registration
from registration.snitch import cache_snitch_config, handle_registration_snitch
from registration.ui.views.recruiter import RegistrationRecruiterView
from registration.ui.views.registration import RegistrationView
from registration.ui.views.response import RegistrationResponseView

if TYPE_CHECKING:
    from main import RoyalSteward


class RegistrationCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot
        self.service = bot.services.registrations
        self.bot.events.subscribe(RegistrationChangedEvent, self.handle_registration_changed)
        self.snitch_cache = False
        self.snitch_channel: int | None = None
        self.snitch_regex: re.Pattern[str] | None = None

    async def cog_load(self) -> None:
        self.bot.create_task(
            self.refresh_active_registration_posts(),
            name="refresh_active_registration_posts",
        )

    def cog_unload(self) -> None:
        self.bot.events.unsubscribe(RegistrationChangedEvent, self.handle_registration_changed)

    async def handle_registration_changed(self, event: RegistrationChangedEvent) -> None:
        await self.update_registration_message(event.registration)

    async def refresh_active_registration_posts(self) -> None:
        await refresh_active_registration_posts(self)

    async def _set_snitch_regex(self):
        await cache_snitch_config(self)

    async def submit_citizen_application(self, registration: Registration):
        await self.service.submit_citizen_application(registration)

    async def reject_registration(self, registration: Registration):
        await self.service.reject_registration(registration)

    async def accept_registration(
        self,
        registration: Registration,
        force: bool,
    ):
        if not registration.data.snitch_hit and not force:
            raise BadStateException(
                "Registration snitch has not yet been hit. "
                f"Run `/registration approve force:True` to approve `{registration.in_game_name}` anyway."
            )

        citizen = await self.service.accept_registration(registration, force)
        return citizen

    async def _registration_from_thread(self, interaction: discord_utils.Interaction) -> Registration:
        return await registration_from_thread(self, interaction)

    async def _require_mod(self, interaction: discord_utils.Interaction, action: str) -> None:
        await require_mod(interaction, action)

    async def _send_permission_commands(self, interaction: discord_utils.Interaction, citizen) -> None:
        await send_permission_commands(self, interaction, citizen)

    async def update_registration_message(self, registration: Registration):
        await update_registration_message(self, registration)

    root_group = app_commands.Group(
        name="registration",
        description="Collection of commands used to configure citizen registration.",
    )

    edit_panel = app_commands.checks.has_permissions(administrator=True)(
        app_commands.default_permissions(administrator=True)(
            root_group.command(
                name="edit-panel",
                description="[ADMIN] Edit the registration panel.",
            )(configuration.edit_panel)
        )
    )

    approve = app_commands.describe(force="Approve even if the registration snitch has not been hit.")(
        root_group.command(
            name="approve",
            description="[MOD] Approve the registration in this thread.",
        )(decisions.approve_registration)
    )

    deny = root_group.command(
        name="deny",
        description="[MOD] Deny the registration in this thread.",
    )(decisions.deny_registration)

    set_recruiter = app_commands.autocomplete(ign=ign_autocomplete)(
        app_commands.describe(
            user="Discord user for the recruiting citizen.",
            ign="In-game name for the recruiting citizen.",
        )(
            root_group.command(
                name="set-recruiter",
                description="Set the recruiter for the registration in this thread.",
            )(recruiter_command.set_recruiter)
        )
    )

    panel = app_commands.checks.has_permissions(administrator=True)(
        app_commands.default_permissions(administrator=True)(
            root_group.command(name="panel", description="[ADMIN] Setup the registration panel here.")(
                configuration.post_panel
            )
        )
    )

    set_registration_snitch = app_commands.checks.has_permissions(administrator=True)(
        app_commands.default_permissions(administrator=True)(
            root_group.command(
                name="set-snitch",
                description="[ADMIN] Setup the snitch to listen for and where to listen.",
            )(configuration.set_registration_snitch)
        )
    )

    set_duchies = app_commands.checks.has_permissions(administrator=True)(
        app_commands.default_permissions(administrator=True)(
            root_group.command(
                name="set-duchies",
                description="[ADMIN] Setup the duchies to consider for registration.",
            )(configuration.set_duchies)
        )
    )

    @commands.Cog.listener()
    async def on_message(self, message: discord_utils.Message):
        await handle_registration_snitch(self, message)


async def setup(bot: "RoyalSteward"):
    await bot.add_cog(RegistrationCog(bot), guild=cfg.GUILD)
    bot.add_view(RegistrationView())
    bot.add_view(RegistrationResponseView())
    bot.add_view(RegistrationRecruiterView())
