from typing import TYPE_CHECKING

import discord_utils
from discord_utils import app_commands
from discord_utils.ext import commands, tasks

import config as cfg
from farms.autocomplete import farm_autocomplete
from farms.commands import manage
from farms.commands import panel as panel_command
from farms.commands import view as view_command
from farms.kira import handle_kira_message
from farms.panel_refresh import refresh_panel_after_change
from libs.events import FarmChangedEvent

if TYPE_CHECKING:
    from main import RoyalSteward

PANEL_REFRESH_SECONDS = 60


class FarmTrackCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot
        self.service = bot.services.farms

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

    set = app_commands.autocomplete(name=farm_autocomplete)(
        app_commands.describe(
            name="Farm name.",
            posxyz="Farm position, for example: 123 64 -456.",
            regrow_time="Regrow interval, for example: 12h 35m, 90m, or 30m 2h.",
            farm_time="Expected farming duration, for example: 30m.",
            requirements="Optional farming requirements.",
            info="Optional farm info.",
            layers="Optional number of farm layers to create or keep.",
        )(
            root_group.command(
                name="set",
                description="[FARMERS MOD] Set or delete a farm. Passing only name deletes it.",
            )(manage.set_farm)
        )
    )

    set_farmers_mod = app_commands.checks.has_permissions(administrator=True)(
        app_commands.default_permissions(administrator=True)(
            root_group.command(
                name="set_farmers_mod",
                description="[ADMIN] Set the role permitted to make farm changes.",
            )(manage.set_farmers_mod)
        )
    )

    view = app_commands.autocomplete(name=farm_autocomplete)(
        app_commands.describe(name="Farm name.")(
            root_group.command(
                name="view",
                description="View a tracked farm.",
            )(view_command.view_farm)
        )
    )

    panel = app_commands.checks.has_permissions(administrator=True)(
        app_commands.default_permissions(administrator=True)(
            root_group.command(
                name="panel",
                description="[ADMIN] Create or replace the live farms panel in this channel.",
            )(panel_command.post_panel)
        )
    )

    @commands.Cog.listener()
    async def on_message(self, message: discord_utils.Message) -> None:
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


async def setup(bot: "RoyalSteward") -> None:
    await bot.add_cog(FarmTrackCog(bot), guild=cfg.GUILD)
