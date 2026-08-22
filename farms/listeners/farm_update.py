import logging
import re
import time

import discord

from libs.discord_utils.users import is_kira
from farms.models import Farm

log = logging.getLogger(__name__)

FARM_EVENT_REGEX = re.compile(r"\*\*\[([^\]]+)\]\*\*.*?\b(started|finished):\s*(.+)", re.IGNORECASE)

async def handle_farm_event(message: discord.Message):
    if not is_kira(message.author):
        return

    event = _farm_event_from_message(message.content)
    if not event:
        return

    action, farm_name, player_name = event
    now = time.time()

    farm = await Farm.get_or_none(name__iexact=farm_name)
    if farm is None:
        return

    action = action+"_time"
    setattr(farm, action, now)
    farm.last_user = player_name
    await farm.save()


def _farm_event_from_message(content: str) -> tuple[str, str, str | None] | None:
    if match := FARM_EVENT_REGEX.search(content):
        return match.group(2).lower(), match.group(3), match.group(1).strip()
    return None
