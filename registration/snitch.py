import re

import discord_utils

import config as cfg


async def cache_snitch_config(cog) -> None:
    cog.snitch_cache = True
    cog.snitch_channel = await cog.key_values.get_int(key=cfg.REGISTRATION_SNITCH_CHANNEL_ID_KEY)

    snitch = await cog.key_values.get(key=cfg.REGISTRATION_SNITCH_NAME_KEY)
    snitch_group = await cog.key_values.get(key=cfg.REGISTRATION_SNITCH_GROUP_KEY)
    if not snitch or not snitch_group:
        cog.snitch_regex = None
        return

    pattern = rf"`\[{re.escape(snitch_group)}\]`\s+\*\*(.+?)\*\*\s+is at {re.escape(snitch)}"
    cog.snitch_regex = re.compile(pattern)


async def handle_registration_snitch(cog, message: discord_utils.Message) -> None:
    if message.author.id != cfg.KIRA_USER_ID:
        return

    if not cog.snitch_cache:
        await cache_snitch_config(cog)

    if cog.snitch_channel != message.channel.id or cog.snitch_regex is None:
        return

    match = cog.snitch_regex.search(message.content)
    if match:
        await cog.service.hit_registration_snitch(match.group(1))
