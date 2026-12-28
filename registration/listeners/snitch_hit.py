import re
from functools import lru_cache

import discord

from libs.discord_utils.users import is_kira
from libs.kira import plain_name
from registration.models import Registration
from registration.settings import SNITCH_GROUP, SNITCH_NAME


async def handle_registration_snitch(message: discord.Message) -> None:
    if not is_kira(message.author):
        return

    regex = _snitch_regex(SNITCH_NAME.value, SNITCH_GROUP.value)
    if regex is None:
        return

    # Kira may put several hits in one message
    for name in dict.fromkeys(plain_name(name) for name in regex.findall(message.content)):
        await hit_registration_snitch(name)


@lru_cache(maxsize=4)
def _snitch_regex(snitch: str | None, snitch_group: str | None) -> re.Pattern[str] | None:
    if not snitch or not snitch_group:
        return None
    return re.compile(rf"`\[{re.escape(snitch_group)}\]`\s+\*\*(.+?)\*\*\s+is at {re.escape(snitch)}")


async def hit_registration_snitch(ign: str) -> Registration | None:
    registration = await Registration.get_or_none(in_game_name=ign)
    if registration is None:
        return None

    registration.snitch_hit = True
    await registration.save(update_fields=["data"])
    return registration
