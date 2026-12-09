from datetime import datetime

from tortoise.functions import Count

import config as cfg
from citizens.models import Citizen
from libs.discord_utils.messages import send_to_updates_channel
from libs.leaderboards import Leaderboard
from registration.models import Recruitment
from registration.settings import UPDATES_CHANNEL


async def ranked_recruiters(start: datetime, end: datetime | None) -> list[tuple[str, int]]:
    """(recruiter IGN, accepted recruits) between start and end, most first."""
    query = Recruitment.filter(recruited_at__gte=int(start.timestamp()))
    if end is not None:
        query = query.filter(recruited_at__lt=int(end.timestamp()))

    counts = await query.annotate(count=Count("id")).group_by("recruiter_id").values("recruiter_id", "count")
    names = dict(
        await Citizen.filter(id__in=[row["recruiter_id"] for row in counts]).values_list("id", "in_game_name")
    )
    return sorted(
        ((names[row["recruiter_id"]], row["count"]) for row in counts if row["recruiter_id"] in names),
        key=lambda row: (-row[1], row[0].casefold()),
    )


async def _post_recruiting_update(**message) -> bool:
    return await send_to_updates_channel(UPDATES_CHANNEL.value, **message)


RECRUITING_LEADERBOARD = Leaderboard(
    name="Recruiting Leaderboard",
    query=ranked_recruiters,
    counted="recruit(s) accepted",
    people="recruiter(s)",
    empty="accepted recruits",
    post_update=_post_recruiting_update,
    last_month_key=cfg.RECRUITING_LEADERBOARD_LAST_MONTH_KEY,
    live_channel_key=cfg.RECRUITING_LIVE_LEADERBOARD_CHANNEL_ID_KEY,
    live_message_key=cfg.RECRUITING_LIVE_LEADERBOARD_MESSAGE_ID_KEY,
)
