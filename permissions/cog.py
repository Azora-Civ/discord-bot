import logging
import re
from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands

import config as cfg
import globals
from permissions.commands.fix import fix
from permissions.commands.list_config import list_config
from permissions.commands.list_permissions import list_permissions, my_permissions
from permissions.commands.set import set
from permissions.commands.import_membership import import_memberships
from permissions.models import PermissionLevel, Permission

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
        description="Commands for binding a civ namelayer to a discord role.",
    )

    set = root_group.command(
        name="set",
        description="[ADMIN] Set a permission to a namelayer for a player or role. (DEFAULT to unset)",
    )(set)

    configured = root_group.command(
        name="configured",
        description="[MOD] List configured permissions created with /perms set.",
    )(list_config)

    import_memberships = root_group.command(
        name="import",
        description="[ADMIN] use the jsmacros bot to fully sync the permissions.",
    )(import_memberships)

    check = root_group.command(
        name="fix",
        description="[ADMIN] List commands needed to align the permissions for a player or namelayer.",
    )(fix)

    list = root_group.command(
        name="list",
        description=(
            "[ADMIN] List the perms for a namelayer or player. Shows both what they should/shouldn't have."
        ),
    )(list_permissions)

    mine = root_group.command(
        name="me",
        description="List the namelayers you have perms to or alternatively should have.",
    )(my_permissions)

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

            await Permission.get_or_create(
                namelayer=parts[1],
                ign=parts[2],
                level=level,
            )


async def setup(bot: "RoyalSteward"):
    await bot.add_cog(PermissionsCog(bot), guild=globals.guild)
