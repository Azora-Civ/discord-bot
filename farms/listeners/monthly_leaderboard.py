import logging
from datetime import UTC, datetime

import config as cfg
from farms.stats import post_farm_update, ranked_completions
from farms.ui.leaderboard_panel import farm_leaderboard_panel
from libs.key_value import KeyValue

log = logging.getLogger(__name__)


def month_key(moment: datetime | None = None) -> str:
    moment = moment or datetime.now(UTC)
    return f"{moment.year:04}-{moment.month:02}"


def previous_month_start(month_start: datetime) -> datetime:
    if month_start.month == 1:
        return month_start.replace(year=month_start.year - 1, month=12)
    return month_start.replace(month=month_start.month - 1)


async def post_monthly_leaderboard_if_due(now: datetime | None = None) -> None:
    """Once per calendar month (UTC), post the previous month's leaderboard to the updates channel."""
    now = now or datetime.now(UTC)
    current = month_key(now)

    last = await KeyValue.get_str(cfg.FARMS_LEADERBOARD_LAST_MONTH_KEY)
    if last is None:
        await KeyValue.set_str(cfg.FARMS_LEADERBOARD_LAST_MONTH_KEY, current)
        return
    if last == current:
        return

    end = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    start = previous_month_start(end)
    month_name = start.strftime("%B %Y")

    rows = await ranked_completions(int(start.timestamp()), int(end.timestamp()))
    posted = await post_farm_update(
        **farm_leaderboard_panel(rows, f"in {month_name}", title=f"Farm Leaderboard — {month_name}")
    )
    if posted:
        log.info("Posted farm leaderboard for %s", month_name)
        await KeyValue.set_str(cfg.FARMS_LEADERBOARD_LAST_MONTH_KEY, current)
