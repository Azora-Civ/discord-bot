from discord import Role

import globals


async def get_role(id: int) -> Role | None:
    if id is None:
        return None

    guild = globals.guild
    return guild.get_role(id) or await guild.fetch_role(id)
