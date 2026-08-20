from collections.abc import Sequence

import discord
from discord import Member

import config as cfg
from libs.discord_utils.general import get_guild


async def get_member(user_id: int) -> Member | None:
    guild = await get_guild()
    try:
        return guild.get_member(user_id) or await guild.fetch_member(user_id)
    except discord.NotFound:
        return None


async def get_members(user_ids: Sequence[int]) -> Sequence[Member]:
    guild = await get_guild()

    cached_members = [
        guild.get_member(user_id) for user_id in user_ids
    ]

    # fill in cache misses
    missing_ids = [
        user_id
        for user_id, member in zip(user_ids, cached_members)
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


async def is_mod(interaction: discord.Interaction):
    user = interaction.user
    if not isinstance(user, discord.Member):
        return False

    if user.guild_permissions.administrator:
        return True

    if cfg.CITIZEN_MOD_ROLE_ID is None:
        return False

    return any(role.id == cfg.CITIZEN_MOD_ROLE_ID for role in user.roles)
