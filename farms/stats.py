import logging

import discord
from tortoise.functions import Count

import config as cfg
from farms.models import FarmCompletion
from libs.discord_utils.messages import get_channel
from libs.key_value import KeyValue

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
    channel_id = await KeyValue.get_int(cfg.FARMS_UPDATES_CHANNEL_ID_KEY)
    if channel_id is None:
        return False

    channel = await get_channel(channel_id)
    if not isinstance(channel, discord.abc.Messageable):
        log.warning("Farm updates channel %s is missing or not a text channel", channel_id)
        return False

    await channel.send(**message)
    return True
