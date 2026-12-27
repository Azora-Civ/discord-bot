from typing import TYPE_CHECKING

import discord
from discord import app_commands
from discord.ext import commands
from tortoise.signals import post_delete, post_save

import globals
from citizens.listeners.citizen_changed import NO_SYNC_FIELDS
from citizens.models import Citizen
from creative.access import manager
from creative.commands.set import set_level
from creative.commands.view import list_access, show_info
from creative.settings import LEVEL_ROLES

if TYPE_CHECKING:
    from main import RoyalSteward


class CreativeCog(commands.Cog):
    async def cog_load(self) -> None:
        for setting in LEVEL_ROLES.values():
            setting.on_change = manager.request_sync
        await manager.start()

    async def cog_unload(self) -> None:
        await manager.stop()

    @commands.Cog.listener()
    async def on_member_update(self, before: discord.Member, after: discord.Member) -> None:
        if before.roles != after.roles:
            manager.request_sync()

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        manager.request_sync()

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        manager.request_sync()


@post_save(Citizen)
async def citizen_saved(sender, instance: Citizen, created, using_db, update_fields) -> None:
    if update_fields is None or not set(update_fields) <= NO_SYNC_FIELDS:
        manager.request_sync()


@post_delete(Citizen)
async def citizen_deleted(sender, instance: Citizen, using_db) -> None:
    manager.request_sync()


async def setup(bot: "RoyalSteward") -> None:
    await bot.add_cog(CreativeCog(), guild=globals.guild)

    root_group = app_commands.Group(
        name="creative",
        description="Commands for managing the creative server.",
    )

    root_group.command(
        name="access",
        description="[CREATIVE MOD] Set what someone can do on the creative server.",
    )(set_level)

    root_group.command(
        name="list",
        description="[CREATIVE MOD] List who has access to the creative server.",
    )(list_access)

    root_group.command(
        name="info",
        description="Show the creative server's IP, whether it is up, who is online, and your permission level.",
    )(show_info)

    bot.tree.add_command(root_group, guild=globals.guild)
