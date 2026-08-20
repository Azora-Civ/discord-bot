import logging
import re
from typing import TYPE_CHECKING

import discord_utils
from discord_utils import app_commands
from discord_utils.ext import commands

import config as cfg
from citizens.autocomplete import ign_autocomplete
from libs.orm_models import GroupPermissionRecord
from permissions.autocomplete import namelayer_autocomplete
from permissions.commands import configuration, inspect
from permissions.models import Permission, PermissionLevel

if TYPE_CHECKING:
    from main import RoyalSteward

REGEX = re.compile(r"^Running command `(.+?)` as .+$")
log = logging.getLogger(__name__)


class PermissionsCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot
        self.service = bot.services.permissions

    root_group = app_commands.Group(
        name="perms",
        description="Commands for binding a civ namelayer to a discord_utils role.",
    )

    set = app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)(
        app_commands.checks.has_permissions(administrator=True)(
            app_commands.default_permissions(administrator=True)(
                root_group.command(
                    name="set",
                    description="[ADMIN] Set a permission to a namelayer for a player or role. (DEFAULT to unset)",
                )(configuration.set_permission)
            )
        )
    )

    configured = app_commands.autocomplete(ign=ign_autocomplete, namelayer=namelayer_autocomplete)(
        app_commands.describe(
            role="Only show permissions configured for this role.",
            user="Only show direct permissions for this user's linked IGN.",
            ign="Only show direct permissions for this IGN.",
            namelayer="Only show permissions configured for this namelayer.",
        )(
            root_group.command(
                name="configured",
                description="[MOD] List configured permissions created with /perms set.",
            )(configuration.configured_permissions)
        )
    )

    import_memberships = app_commands.checks.has_permissions(administrator=True)(
        app_commands.default_permissions(administrator=True)(
            root_group.command(
                name="import",
                description="[ADMIN] use the jsmacros bot to fully sync the permissions.",
            )(configuration.import_memberships)
        )
    )

    check = app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)(
        app_commands.checks.has_permissions(administrator=True)(
            app_commands.default_permissions(administrator=True)(
                root_group.command(
                    name="fix",
                    description="[ADMIN] List commands needed to align the permissions for a player or namelayer.",
                )(inspect.fix_permissions)
            )
        )
    )

    list = app_commands.autocomplete(namelayer=namelayer_autocomplete, ign=ign_autocomplete)(
        app_commands.checks.has_permissions(administrator=True)(
            app_commands.default_permissions(administrator=True)(
                root_group.command(
                    name="list",
                    description=(
                        "[ADMIN] List the perms for a namelayer or player. Shows both what they should/shouldn't have."
                    ),
                )(inspect.list_permissions)
            )
        )
    )

    mine = root_group.command(
        name="me",
        description="List the namelayers you have perms to or alternatively should have.",
    )(inspect.my_permissions)

    @commands.Cog.listener()
    async def on_message(self, message: discord_utils.Message):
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

            record = await GroupPermissionRecord.filter(namelayer__iexact=parts[1]).first()
            namelayer = record.namelayer if record else None

            if not namelayer:
                return

            perm = Permission(
                namelayer=namelayer,
                ign=parts[2],
                level=level,
            )

            await self.service.update_actual_user_permission(perm)


async def setup(bot: "RoyalSteward"):
    await bot.add_cog(PermissionsCog(bot), guild=cfg.GUILD)
