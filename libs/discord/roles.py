from collections.abc import Sequence

from discord import Role

from libs.discord.general import get_guild


async def get_guild_roles(client, user_ids: list[int]) -> Sequence[Role]:
    guild = await get_guild(client)
    members = await guild.query_members(
        user_ids=user_ids,
    )

    roles = set(role for member in members for role in member.roles)

    return list(roles)
