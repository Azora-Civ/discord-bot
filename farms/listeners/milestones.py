import discord

from farms.models import FarmCompletion
from farms.settings import MILESTONES
from farms.stats import post_farm_update
from libs.discord_utils.formatting import citizen_mention


async def announce_milestone(player: str) -> None:
    total = await FarmCompletion.filter(player=player).count()
    if total not in MILESTONES.value:
        return

    name = discord.utils.escape_markdown(await citizen_mention(player) or player)
    text = "their first farm" if total == 1 else f"their {ordinal(total)} farm"
    await post_farm_update(
        content=f"🌾 {name} just finished {text}!",
        allowed_mentions=discord.AllowedMentions.none(),
    )


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n:,}{suffix}"
