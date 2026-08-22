from collections.abc import Sequence

import discord
from discord import Member, User

import config as cfg
import globals
from libs.key_value import KeyValue


async def get_user(user_id: int) -> User | None:
    bot = globals.bot
    try:
        return bot.get_user(user_id) or await bot.fetch_user(user_id)
    except discord.NotFound:
        return None

def is_kira(user: User | Member | None) -> bool:
    if user is None:
        return False
    return user.id == cfg.KIRA_USER_ID


async def get_member(user_id: int) -> Member | None:
    guild = globals.guild
    try:
        return guild.get_member(user_id) or await guild.fetch_member(user_id)
    except discord.NotFound:
        return None


async def get_members(user_ids: Sequence[int]) -> Sequence[Member]:
    guild = globals.guild

    cached_members = [
        guild.get_member(user_id) for user_id in user_ids
    ]

    # fill in cache misses
    missing_ids = [
        user_id
        for user_id, member in zip(user_ids, cached_members, strict=False)
        if member is None
    ]

    for i in range(0, len(missing_ids), 100):
        await guild.query_members(
            user_ids=missing_ids[i:i + 100],
            cache=True,
        )

    return [
        member
        for user_id in user_ids
        if (member := guild.get_member(user_id)) is not None
    ]


async def is_citizen_mod(interaction: discord.Interaction):
    user = interaction.user
    if not isinstance(user, discord.Member):
        return False

    if user.guild_permissions.administrator:
        return True

    if cfg.CITIZEN_MOD_ROLE_ID is None:
        return False

    return any(role.id == cfg.CITIZEN_MOD_ROLE_ID for role in user.roles)

async def is_agriculture_mod(interaction: discord.Interaction):
    user = interaction.user
    if not isinstance(user, discord.Member):
        return False

    if user.guild_permissions.administrator:
        return True

    if cfg.FARMS_MOD_ROLE_ID_KEY is None:
        return False

    mod_role_id = await KeyValue.get_int(cfg.FARMS_MOD_ROLE_ID_KEY)
    if mod_role_id is None:
        return False

    return any(role.id == mod_role_id for role in user.roles)
