from datetime import datetime

import config as cfg
from farms.stats import post_farm_update, ranked_completions
from libs.leaderboards import Leaderboard


async def _rows(start: datetime, end: datetime | None) -> list[tuple[str, int]]:
    return await ranked_completions(int(start.timestamp()), None if end is None else int(end.timestamp()))


FARM_LEADERBOARD = Leaderboard(
    name="Farm Leaderboard",
    query=_rows,
    counted="farm(s) finished",
    people="player(s)",
    empty="finished farms",
    post_update=post_farm_update,
    last_month_key=cfg.FARMS_LEADERBOARD_LAST_MONTH_KEY,
    live_channel_key=cfg.FARMS_LIVE_LEADERBOARD_CHANNEL_ID_KEY,
    live_message_key=cfg.FARMS_LIVE_LEADERBOARD_MESSAGE_ID_KEY,
)
