import re

import discord

import config as cfg
import globals
from libs.key_value import KeyValue
from registration.models import Registration


async def handle_registration_snitch(message: discord.Message) -> None:
    if message.author.id != cfg.KIRA_USER_ID:
        return

    if globals.registration_snitch_regex is None:
        return

    match = globals.registration_snitch_regex.search(message.content)
    if match:
        await hit_registration_snitch(match.group(1))

async def cache_snitch_config() -> None:
    snitch = await KeyValue.get_str(cfg.REGISTRATION_SNITCH_NAME_KEY)
    snitch_group = await KeyValue.get_str(cfg.REGISTRATION_SNITCH_GROUP_KEY)
    if not snitch or not snitch_group:
        globals.registration_snitch_regex = None
        return

    pattern = rf"`\[{re.escape(snitch_group)}\]`\s+\*\*(.+?)\*\*\s+is at {re.escape(snitch)}"
    globals.registration_snitch_regex = re.compile(pattern)

async def hit_registration_snitch(ign: str) -> Registration | None:
    registration = await Registration.get_or_none(in_game_name=ign)
    if registration is None:
        return None

    registration.snitch_hit = True
    await registration.save(update_fields=["data"])
    return registration
