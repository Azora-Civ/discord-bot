from collections.abc import Sequence

import discord
from discord import Member

import config as cfg
from libs.discord.general import get_guild


async def get_member(client, user_id: int) -> Member | None:
    guild = await get_guild(client)
    try:
        return guild.get_member(user_id) or await guild.fetch_member(user_id)
    except discord.NotFound:
        return None


async def get_members(client) -> Sequence[Member]:
    guild = await get_guild(client)
    return guild.members


async def is_mod(interaction: discord.Interaction):
    user = interaction.user
    if not isinstance(user, discord.Member):
        return False

    if user.guild_permissions.administrator:
        return True

    if cfg.CITIZEN_MOD_ROLE_ID is None:
        return False

    return any(role.id == cfg.CITIZEN_MOD_ROLE_ID for role in user.roles)
