from discord import Guild
import globals

import config as cfg


async def get_guild() -> Guild:
    bot = globals.bot

    return bot.get_guild(cfg.GUILD_ID) or await bot.fetch_guild(cfg.GUILD_ID)
