from typing import List

from discord import Role, Member
import globals


async def get_roles(user_ids: list[int]) -> list[Role]:
    guild = globals.guild

    members: List[Member] = []
    for i in range(0, len(user_ids), 100):
        members.extend(
            await guild.query_members(user_ids=user_ids[i:i + 100])
        )

    return list({
        role
        for member in members
        for role in member.roles
        if not role.is_default()
    })

async def get_role(client, id: int) -> Role | None:
    if id is None: return None

    guild = await get_guild(client)
    return guild.get_role(id) or await guild.fetch_role(id)
