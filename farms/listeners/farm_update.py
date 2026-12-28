import logging
import re
import time

import discord

from farms.leaderboard import FARM_LEADERBOARD
from farms.listeners.milestones import announce_milestone
from farms.models import Farm, FarmCompletion
from libs.discord_utils.users import is_kira
from libs.kira import plain_name

log = logging.getLogger(__name__)

FARM_EVENT_REGEX = re.compile(r"\*\*\[([^\]]+)\]\*\*.*?\b(started|finished):\s*(.+)", re.IGNORECASE)

async def handle_farm_event(message: discord.Message):
    if not is_kira(message.author):
        return

    completed = False
    for action, farm_name, player_name in farm_events(message.content):
        completed |= await _apply_event(action, farm_name, player_name)

    if completed:
        await FARM_LEADERBOARD.refresh_live_safely()


async def _apply_event(action: str, farm_name: str, player_name: str) -> bool:
    """Returns whether a run was completed."""
    now = int(time.time())

    farm = await Farm.get_or_none(name__iexact=farm_name)
    if farm is None:
        return False

    setattr(farm, f"{action}_time", now)
    farm.last_user = player_name
    await farm.save()

    if action != "finished" or not player_name:
        return False

    await FarmCompletion.create(player=player_name, farm_name=farm.name, finished_at=now)
    try:
        await announce_milestone(player_name)
    except Exception:
        log.exception("Failed to announce farm milestone for %s", player_name)
    return True


def farm_events(content: str) -> list[tuple[str, str, str]]:
    """The (action, farm, player) of each line about a farm: Kira may put several chat messages in one."""
    matches = (FARM_EVENT_REGEX.search(line) for line in content.splitlines())
    return [(match.group(2).lower(), match.group(3).strip(), plain_name(match.group(1))) for match in matches if match]
