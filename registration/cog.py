import re

import discord
from discord import app_commands
from discord.ext import commands

import config as cfg
from citizens.autocomplete import ign_autocomplete
from registration.actions import registration_from_thread, require_mod, send_permission_commands
from libs.events import RegistrationChangedEvent
from libs.exceptions import BadStateException
from registration.commands import configuration, decisions
from registration.commands import recruiter as recruiter_command
from registration.models import Registration, RegistrationStatus
from registration.forum_posts import refresh_active_registration_posts, update_registration_message
from registration.snitch import cache_snitch_config, handle_registration_snitch
from registration.ui.views.recruiter import RegistrationRecruiterView
from registration.ui.views.registration import RegistrationView
from registration.ui.views.response import RegistrationResponseView


class RegistrationCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.service = bot.registration_service
        self.bot.events.subscribe(RegistrationChangedEvent, self.handle_registration_changed)
        self.snitch_cache = False
        self.snitch_channel: int | None = None
        self.snitch_regex: re.Pattern[str] | None = None

    @property
    def key_values(self):
        return self.bot.db.key_values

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

    async def _registration_from_thread(self, interaction: discord.Interaction) -> Registration:
        return await registration_from_thread(self, interaction)

    async def _require_mod(self, interaction: discord.Interaction, action: str) -> None:
        await require_mod(interaction, action)

    async def _send_permission_commands(self, interaction: discord.Interaction, citizen) -> None:
        await send_permission_commands(self, interaction, citizen)

    async def update_registration_message(self, registration: Registration):
        await update_registration_message(self, registration)

    root_group = app_commands.Group(
        name="registration",
        description="Collection of commands used to configure citizen registration.",
    )

    @root_group.command(
        name="edit-panel",
        description="[ADMIN] Edit the registration panel.",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def edit_panel(self, interaction: discord.Interaction):
        await configuration.edit_panel(self, interaction)

    @root_group.command(
        name="approve",
        description="[MOD] Approve the registration in this thread.",
    )
    @app_commands.describe(force="Approve even if the registration snitch has not been hit.")
    async def approve(self, interaction: discord.Interaction, force: bool = False):
        await decisions.approve_registration(self, interaction, force=force)

    @root_group.command(
        name="deny",
        description="[MOD] Deny the registration in this thread.",
    )
    async def deny(self, interaction: discord.Interaction):
        await decisions.deny_registration(self, interaction)

    @root_group.command(
        name="set-recruiter",
        description="Set the recruiter for the registration in this thread.",
    )
    @app_commands.describe(
        user="Discord user for the recruiting citizen.",
        ign="In-game name for the recruiting citizen.",
    )
    @app_commands.autocomplete(ign=ign_autocomplete)
    async def set_recruiter(
        self,
        interaction: discord.Interaction,
        user: discord.Member | None = None,
        ign: str | None = None,
    ):
        await recruiter_command.set_recruiter(self, interaction, user=user, ign=ign)

    @root_group.command(name="panel", description="[ADMIN] Setup the registration panel here.")
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def panel(self, interaction: discord.Interaction):
        await configuration.post_panel(self, interaction)

    @root_group.command(
        name="set-snitch",
        description="[ADMIN] Setup the snitch to listen for and where to listen.",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def set_registration_snitch(
        self,
        interaction: discord.Interaction,
        snitch: str,
        snitch_group: str,
        channel: discord.TextChannel,
    ):
        await configuration.set_registration_snitch(
            self,
            interaction,
            snitch=snitch,
            snitch_group=snitch_group,
            channel=channel,
        )

    @root_group.command(
        name="set-duchies",
        description="[ADMIN] Setup the duchies to consider for registration.",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def set_duchies(self, interaction: discord.Interaction):
        await configuration.set_duchies(self, interaction)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        await handle_registration_snitch(self, message)


async def setup(bot: commands.Bot):
    await bot.add_cog(RegistrationCog(bot), guild=cfg.GUILD)
    bot.add_view(RegistrationView())
    bot.add_view(RegistrationResponseView())
    bot.add_view(RegistrationRecruiterView())
