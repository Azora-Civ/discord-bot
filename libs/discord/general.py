from discord import Client, Guild

import config as cfg


async def get_guild(client: Client) -> Guild:
    return client.get_guild(cfg.GUILD_ID) or await client.fetch_guild(cfg.GUILD_ID)
