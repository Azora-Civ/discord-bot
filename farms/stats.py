import logging

from tortoise.functions import Count

from farms.models import FarmCompletion
from farms.settings import UPDATES_CHANNEL
from libs.discord_utils.messages import send_to_updates_channel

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
    return await send_to_updates_channel(UPDATES_CHANNEL.value, **message)
