"""Shared leaderboard plumbing: the embed, a live message edited in place for the current month, and a
once-a-month post of last month's final standings."""

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import discord

from libs.discord_utils.formatting import citizen_mention
from libs.discord_utils.messages import get_message, respond
from libs.exceptions import BadRequestException
from libs.key_value import KeyValue

log = logging.getLogger(__name__)

LEADERBOARD_SIZE = 20

Rows = list[tuple[str, int]]
# (start, end) in UTC -> rows ranked best first; end None means "until now".
RowsQuery = Callable[[datetime, datetime | None], Awaitable[Rows]]


def leaderboard_message(
    rows: Rows, *, title: str, period: str, counted: str, people: str, empty: str
) -> dict[str, object]:
    """rows: everyone in the period, ranked. period reads like "in the last 30d"; counted like "farm(s) finished";
    people like "player(s)"; empty like "finished farms". Only the top LEADERBOARD_SIZE are listed, the footer
    totals everyone."""
    embed = discord.Embed(title=title, color=discord.Color.green())

    if not rows:
        embed.description = f"No {empty} {period}."
        return {"embed": embed}

    embed.description = "\n".join(
        f"`{rank:>2}.` **{discord.utils.escape_markdown(name)}** — {count}"
        for rank, (name, count) in enumerate(rows[:LEADERBOARD_SIZE], 1)
    )
    embed.set_footer(text=f"{sum(count for _, count in rows)} {counted} {period} by {len(rows)} {people}")
    return {"embed": embed}


def month_start(moment: datetime) -> datetime:
    return moment.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def previous_month_start(start: datetime) -> datetime:
    if start.month == 1:
        return start.replace(year=start.year - 1, month=12)
    return start.replace(month=start.month - 1)


def month_key(moment: datetime | None = None) -> str:
    moment = moment or datetime.now(UTC)
    return f"{moment.year:04}-{moment.month:02}"


class Leaderboard:
    """One kind of leaderboard. `post_update` sends to the feature's updates channel and returns whether it did."""

    def __init__(
        self,
        *,
        name: str,
        query: RowsQuery,
        counted: str,
        people: str,
        empty: str,
        post_update: Callable[..., Awaitable[bool]],
        last_month_key: str,
        live_channel_key: str,
        live_message_key: str,
    ):
        self.name = name
        self.query = query
        self.counted = counted
        self.people = people
        self.empty = empty
        self.post_update = post_update
        self.last_month_key = last_month_key
        self.live_keys = (live_channel_key, live_message_key)
        self._live_month: str | None = None

    async def message(self, start: datetime, end: datetime | None, period: str, title: str | None = None):
        rows = await self.query(start, end)
        listed = [(await citizen_mention(name), count) for name, count in rows[:LEADERBOARD_SIZE]]
        return leaderboard_message(
            listed + rows[LEADERBOARD_SIZE:],
            title=title or self.name,
            period=period,
            counted=self.counted,
            people=self.people,
            empty=self.empty,
        )

    # ===== Live message for the current month =====
    async def live_message(self, now: datetime | None = None) -> dict[str, object]:
        now = now or datetime.now(UTC)
        start = month_start(now)
        month_name = start.strftime("%B %Y")
        message = await self.message(start, None, f"so far in {month_name}", f"{self.name} — {month_name}")
        message["embed"].timestamp = now  # shown as "Today at …" next to the footer
        return message

    async def post_live_here(self, interaction: discord.Interaction) -> None:
        """A /config action: post the live message in this channel, replacing any older one."""
        if not isinstance(interaction.channel, discord.abc.Messageable):
            raise BadRequestException("Use /config in the channel where the leaderboard should go.")

        now = datetime.now(UTC)
        message = await interaction.channel.send(**await self.live_message(now))
        channel_key, message_key = self.live_keys
        await KeyValue.set_int(channel_key, message.channel.id)
        await KeyValue.set_int(message_key, message.id)
        self._live_month = month_key(now)
        await respond(interaction, content=f"Live {self.name.lower()} posted here; it replaces any older one.")

    async def refresh_live(self) -> None:
        channel_key, message_key = self.live_keys
        channel_id = await KeyValue.get_int(channel_key)
        message_id = await KeyValue.get_int(message_key)
        if channel_id is None or message_id is None:
            return

        message = await get_message(channel_id, message_id)
        if message is None:
            await KeyValue.filter(key__in=list(self.live_keys)).delete()
            return

        now = datetime.now(UTC)
        await message.edit(**await self.live_message(now))
        self._live_month = month_key(now)

    async def refresh_live_safely(self) -> None:
        try:
            await self.refresh_live()
        except Exception:
            log.exception("Failed to update the live %s", self.name.lower())

    # ===== Monthly =====
    async def post_monthly_if_due(self, now: datetime | None = None) -> None:
        """Once per calendar month (UTC), post last month's standings to the updates channel."""
        now = now or datetime.now(UTC)
        current = month_key(now)

        last = await KeyValue.get_str(self.last_month_key)
        if last is None:
            await KeyValue.set_str(self.last_month_key, current)
        elif last != current:
            end = month_start(now)
            start = previous_month_start(end)
            month_name = start.strftime("%B %Y")
            message = await self.message(start, end, f"in {month_name}", f"{self.name} — {month_name}")
            if await self.post_update(**message):
                log.info("Posted %s for %s", self.name.lower(), month_name)
                await KeyValue.set_str(self.last_month_key, current)

    async def tick(self) -> None:
        """For a periodic loop: posts last month's standings when due and resets the live message when a new
        month starts (and once after startup). Never raises, so the loop keeps running and retries next time."""
        try:
            await self.post_monthly_if_due()
        except Exception:
            log.exception("Failed to post the monthly %s", self.name.lower())

        if self._live_month != month_key():
            await self.refresh_live_safely()
