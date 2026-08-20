import logging
import re

import discord
import discord.ext.commands as commands
from discord import Member, app_commands

import config as cfg
from citizens.autocomplete import ign_autocomplete
from permissions.autocomplete import namelayer_autocomplete
from permissions.commands import configuration, inspect
from permissions.models import Permission, PermissionLevel

REGEX = re.compile(r"^Running command `(.+?)` as .+$")
log = logging.getLogger(__name__)


class PermissionsCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.service = bot.permission_service

    root_group = app_commands.Group(
        name="perms",
        description="Commands for binding a civ namelayer to a discord role.",
    )

    @root_group.command(
        name="set",
        description="[ADMIN] Set a permission to a namelayer for a player or role. (DEFAULT to unset)",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)
    async def set(
        self,
        interaction: discord.Interaction,
        namelayer: str,
        level: PermissionLevel,
        role: discord.Role | None = None,
        user: Member | None = None,
        ign: str | None = None,
    ):
        await configuration.set_permission(
            self,
            interaction,
            namelayer=namelayer,
            level=level,
            role=role,
            user=user,
            ign=ign,
        )

    @root_group.command(
        name="configured",
        description="[MOD] List configured permissions created with /perms set.",
    )
    @app_commands.describe(
        role="Only show permissions configured for this role.",
        user="Only show direct permissions for this user's linked IGN.",
        ign="Only show direct permissions for this IGN.",
        namelayer="Only show permissions configured for this namelayer.",
    )
    @app_commands.autocomplete(ign=ign_autocomplete, namelayer=namelayer_autocomplete)
    async def configured(
        self,
        interaction: discord.Interaction,
        role: discord.Role | None = None,
        user: Member | None = None,
        ign: str | None = None,
        namelayer: str | None = None,
    ):
        await configuration.configured_permissions(
            self,
            interaction,
            role=role,
            user=user,
            ign=ign,
            namelayer=namelayer,
        )

    @root_group.command(name="import", description="[ADMIN] use the jsmacros bot to fully sync the permissions.")
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    async def import_memberships(self, interaction: discord.Interaction) -> None:
        await configuration.import_memberships(self, interaction)

    @root_group.command(
        name="fix", description="[ADMIN] List commands needed to align the permissions for a player or namelayer."
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)
    async def check(
        self,
        interaction: discord.Interaction,
        namelayer: str | None = None,
        user: Member | None = None,
        ign: str | None = None,
    ):
        await inspect.fix_permissions(self, interaction, namelayer=namelayer, user=user, ign=ign)

    @root_group.command(
        name="list",
        description="[ADMIN] List the perms for a namelayer or player. Shows both what they should/shouldn't have.",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)
    async def list(
        self,
        interaction: discord.Interaction,
        namelayer: str | None = None,
        user: Member | None = None,
        ign: str | None = None,
    ) -> None:
        await inspect.list_permissions(self, interaction, namelayer=namelayer, user=user, ign=ign)

    @root_group.command(name="me", description="List the namelayers you have perms to or alternatively should have.")
    async def mine(self, interaction: discord.Interaction):
        await inspect.my_permissions(self, interaction)

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        if not message.author.bot:
            return
        if message.author.id != cfg.KIRA_USER_ID:
            return

        match = REGEX.search(message.content)
        if match:
            command = match.group(1)
            parts = command.split()
            if parts[0] not in ["nlpp", "nlip", "nlrm"]:
                return

            level = parts[3] if len(parts) > 3 else "DEFAULT"
            try:
                level = PermissionLevel[level.upper()]
            except KeyError:
                return

            namelayer = await self.bot.db.group_permissions.correct_namelayer(parts[1])

            if not namelayer:
                return

            perm = Permission(
                namelayer=namelayer,
                ign=parts[2],
                level=level,
            )

            await self.service.update_actual_user_permission(perm)


async def setup(bot: commands.Bot):
    await bot.add_cog(PermissionsCog(bot), guild=cfg.GUILD)
