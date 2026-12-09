from collections.abc import Iterable, Sequence

import discord
from discord import Member, User

import globals
from citizens import settings as citizen_settings
from libs.general_settings import KIRA_USER


async def get_user(user_id: int) -> User | None:
    bot = globals.bot
    try:
        return bot.get_user(user_id) or await bot.fetch_user(user_id)
    except discord.NotFound:
        return None

def is_kira(user: User | Member | None) -> bool:
    if user is None:
        return False
    return user.id == KIRA_USER.value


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


def has_role_or_admin(interaction: discord.Interaction, role_ids: int | Iterable[int] | None) -> bool:
    """True for admins and for members holding any of the given roles."""
    user = interaction.user
    if not isinstance(user, discord.Member):
        return False

    if user.guild_permissions.administrator:
        return True

    if role_ids is None:
        return False
    if isinstance(role_ids, int):
        role_ids = (role_ids,)
    return any(user.get_role(role_id) is not None for role_id in role_ids)


async def is_citizen_mod(interaction: discord.Interaction) -> bool:
    return has_role_or_admin(interaction, citizen_settings.MOD_ROLE.value)


async def is_registration_reviewer(interaction: discord.Interaction) -> bool:
    """Citizen mods plus the extra (unpinged) registration reviewer roles."""
    from registration.settings import REVIEWER_ROLES

    role_ids = [citizen_settings.MOD_ROLE.value, *(REVIEWER_ROLES.value or ())]
    return has_role_or_admin(interaction, [role_id for role_id in role_ids if role_id is not None])
