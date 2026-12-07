import logging

import discord
from tortoise.functions import Count

from farms.models import FarmCompletion
from farms.settings import UPDATES_CHANNEL
from libs.discord_utils.messages import get_channel

log = logging.getLogger(__name__)


async def ranked_completions(start: int, end: int | None = None) -> list[tuple[str, int]]:
    """(player, finished farms) between the unix times `start` and `end`, most first."""
    query = FarmCompletion.filter(finished_at__gte=start)
    if end is not None:
        query = query.filter(finished_at__lt=end)

    rows = await query.annotate(count=Count("id")).group_by("player").values("player", "count")
    return sorted(
        ((row["player"], row["count"]) for row in rows),
        key=lambda row: (-row[1], row[0].casefold()),
    )


async def post_farm_update(**message) -> bool:
    """Send a message to the configured farm updates channel. Returns False if none is usable."""
    channel_id = UPDATES_CHANNEL.value
    if channel_id is None:
        return False

    channel = await get_channel(channel_id)
    if not isinstance(channel, discord.abc.Messageable) or isinstance(channel, discord.ForumChannel):
        log.warning("Farm updates channel %s is missing or not a text channel or thread", channel_id)
        return False

    # Sending into an archived, unlocked thread reopens it, so an archived thread keeps working.
    await channel.send(**message)
    return True
