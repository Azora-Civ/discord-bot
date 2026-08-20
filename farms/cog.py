import discord
from discord import app_commands
from discord.ext import commands, tasks

import config as cfg
from farms.autocomplete import farm_autocomplete
from farms.commands import manage
from farms.commands import panel as panel_command
from farms.commands import view as view_command
from farms.kira import handle_kira_message
from farms.panel_refresh import refresh_panel_after_change
from libs.events import FarmChangedEvent

PANEL_REFRESH_SECONDS = 60


class FarmTrackCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.service = bot.farm_service

    async def cog_load(self) -> None:
        self.bot.events.subscribe(FarmChangedEvent, self.handle_farm_changed)
        self.update_panel.start()

    def cog_unload(self) -> None:
        self.bot.events.unsubscribe(FarmChangedEvent, self.handle_farm_changed)
        self.update_panel.cancel()

    root_group = app_commands.Group(
        name="farms",
        description="Commands for tracking farms.",
    )

    @root_group.command(
        name="set",
        description="[FARMERS MOD] Set or delete a farm. Passing only name deletes it.",
    )
    @app_commands.describe(
        name="Farm name.",
        posxyz="Farm position, for example: 123 64 -456.",
        regrow_time="Regrow interval, for example: 12h 35m, 90m, or 30m 2h.",
        farm_time="Expected farming duration, for example: 30m.",
        requirements="Optional farming requirements.",
        info="Optional farm info.",
        layers="Optional number of farm layers to create or keep.",
    )
    @app_commands.autocomplete(name=farm_autocomplete)
    async def set(
        self,
        interaction: discord.Interaction,
        name: str,
        posxyz: str | None = None,
        regrow_time: str | None = None,
        farm_time: str | None = None,
        requirements: str | None = None,
        info: str | None = None,
        layers: int | None = None,
    ) -> None:
        await manage.set_farm(
            self,
            interaction,
            name=name,
            posxyz=posxyz,
            regrow_time=regrow_time,
            farm_time=farm_time,
            requirements=requirements,
            info=info,
            layers=layers,
        )

    @root_group.command(
        name="set_farmers_mod",
        description="[ADMIN] Set the role permitted to make farm changes.",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def set_farmers_mod(
        self,
        interaction: discord.Interaction,
        role: discord.Role,
    ) -> None:
        await manage.set_farmers_mod(self, interaction, role=role)

    @root_group.command(
        name="view",
        description="View a tracked farm.",
    )
    @app_commands.describe(name="Farm name.")
    @app_commands.autocomplete(name=farm_autocomplete)
    async def view(
        self,
        interaction: discord.Interaction,
        name: str,
    ) -> None:
        await view_command.view_farm(self, interaction, name=name)

    @root_group.command(
        name="panel",
        description="[ADMIN] Create or replace the live farms panel in this channel.",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def panel(self, interaction: discord.Interaction) -> None:
        await panel_command.post_panel(self, interaction)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        await handle_kira_message(self.bot, self.service, message)

    @tasks.loop(seconds=PANEL_REFRESH_SECONDS)
    async def update_panel(self) -> None:
        await self._refresh_panel_after_change()

    @update_panel.before_loop
    async def before_update_panel(self) -> None:
        await self.bot.wait_until_ready()

    async def handle_farm_changed(self, event: FarmChangedEvent) -> None:
        await self._refresh_panel_after_change()

    async def _refresh_panel_after_change(self) -> None:
        await refresh_panel_after_change(self.bot)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(FarmTrackCog(bot), guild=cfg.GUILD)
