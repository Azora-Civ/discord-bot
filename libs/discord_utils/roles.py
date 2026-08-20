from collections.abc import Sequence

from _testcapi import awaitType
from discord_utils import Role

from libs.discord_utils.general import get_guild


async def get_guild_roles(client, user_ids: list[int]) -> Sequence[Role]:
    guild = await get_guild(client)
    members = await guild.query_members(
        user_ids=user_ids,
    )

    roles = set(role for member in members for role in member.roles)

    return list(roles)

async def get_role(client, id: int) -> Role | None:
    if id is None: return None

    guild = await get_guild(client)
    return guild.get_role(id) or await guild.fetch_role(id)
