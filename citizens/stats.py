"""The numbers behind /citizens stats and /citizens view."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from tortoise.functions import Count

from citizens.models import Citizen, CitizenActivity, CitizenCount, Citizenship
from citizens.period import Period
from libs.discord_utils.formatting import utc_based

# The first full day of recording who was seen. Older rows only hold the day someone was last seen by then.
ACTIVITY_SINCE = date(2026, 12, 8)

STILL_PLAYING_AFTER = timedelta(days=7)
# Someone who joined more recently has not had a full week to be seen again.
JUDGED_AFTER = 2 * STILL_PLAYING_AFTER

STAR = "\\*"  # escaped, as two of them would make text italic

Counts = dict[Citizenship, int]


# ===== Citizens per citizenship =====
async def current_counts() -> Counts:
    rows = await Citizen.annotate(count=Count("id")).order_by().group_by("citizenship").values("citizenship", "count")
    found = {Citizenship(row["citizenship"]): row["count"] for row in rows}
    return {citizenship: found.get(citizenship, 0) for citizenship in Citizenship}


async def record_counts(today: date | None = None) -> None:
    """Save today's counts. Called through the day, so the last ones remain."""
    counts = await current_counts()
    await CitizenCount.update_or_create(
        defaults={
            "primaries": counts[Citizenship.PRIMARY_CITIZEN],
            "azorians": counts[Citizenship.CITIZEN],
            "residents": counts[Citizenship.RESIDENT],
        },
        day=today or datetime.now(UTC).date(),
    )


@dataclass
class CountStats:
    counts: Counts  # at the end of the period
    changes: Counts | None  # None if nothing was recorded to compare with
    since: date | None  # set if recording started during the period, so the changes are from then


async def count_stats(period: Period, today: date) -> CountStats | None:
    """None if the counts of that time were not recorded."""
    if period.last >= today:
        counts = await current_counts()
    else:
        record = await CitizenCount.filter(day__lte=period.last).order_by("-day").first()
        if record is None:
            return None
        counts = _counts(record)

    since = None
    before = await CitizenCount.filter(day__lt=period.first).order_by("-day").first()
    if before is None:
        before = await CitizenCount.filter(day__gte=period.first, day__lte=period.last).order_by("day").first()
        since = before.day if before is not None else None
    if before is None:
        return CountStats(counts, None, None)
    old = _counts(before)
    return CountStats(counts, {citizenship: counts[citizenship] - old[citizenship] for citizenship in counts}, since)


def _counts(record: CitizenCount) -> Counts:
    return {
        Citizenship.PRIMARY_CITIZEN: record.primaries,
        Citizenship.CITIZEN: record.azorians,
        Citizenship.RESIDENT: record.residents,
    }


# ===== Activity =====
async def average_per_day(period: Period, today: date) -> float | None:
    """How many citizens were seen per day. None without a full recorded day; today isn't over, so it doesn't count."""
    first = max(period.first, ACTIVITY_SINCE)
    last = min(period.last, today - timedelta(days=1))
    if last < first:
        return None
    seen = await CitizenActivity.filter(day__gte=first, day__lte=last).count()
    return seen / ((last - first).days + 1)


async def unique_seen(period: Period) -> int:
    """How many different citizens were seen, today included."""
    first = max(period.first, ACTIVITY_SINCE)
    rows = await CitizenActivity.filter(day__gte=first, day__lte=period.last).values_list("citizen_id", flat=True)
    return len(set(rows))


async def most_active(period: Period, limit: int) -> list[tuple[Citizen, int]]:
    """The citizens seen on the most days, with that number."""
    first = max(period.first, ACTIVITY_SINCE)
    rows = (
        await CitizenActivity.filter(day__gte=first, day__lte=period.last)
        .annotate(count=Count("id"))
        .group_by("citizen_id")
        .values("citizen_id", "count")
    )
    citizens = {citizen.id: citizen for citizen in await Citizen.all()}
    ranked = [(citizens[row["citizen_id"]], row["count"]) for row in rows if row["citizen_id"] in citizens]
    ranked.sort(key=lambda entry: (-entry[1], entry[0].in_game_name.casefold()))
    return ranked[:limit]


async def days_seen(citizen: Citizen, today: date, days: int) -> list[bool]:
    """Whether they were seen on each of the last days, oldest first and today included."""
    first = today - timedelta(days=days - 1)
    seen = set(await CitizenActivity.filter(citizen_id=citizen.id, day__gte=first).values_list("day", flat=True))
    return [first + timedelta(days=offset) in seen for offset in range(days)]


# ===== Still playing after a week =====
@dataclass
class Retention:
    playing: int
    judged: int
    too_recent: int  # left out

    @property
    def text(self) -> str | None:
        """Like "71%*", where the * refers to the note. None if there is nobody at all."""
        if self.judged:
            return f"{self.playing / self.judged:.0%}{STAR if self.too_recent else ''}"
        return f"Too early to tell{STAR}" if self.too_recent else None

    def note(self, one: str, several: str) -> str | None:
        """Small text that explains the *. `one` and `several` are what to call these people."""
        if not self.too_recent:
            return None
        people = f"1 {one} is" if self.too_recent == 1 else f"{self.too_recent} {several} are"
        return f"-# {STAR} {people} left out for joining too recently (under {JUDGED_AFTER.days} days ago)."


def retention(people: Iterable[tuple[datetime, Citizen | None]], now: datetime) -> Retention:
    """How many were seen a week or more after joining. `people` has when each joined, and None if since removed."""
    result = Retention(0, 0, 0)
    for joined, citizen in people:
        joined = utc_based(joined)
        if now - joined < JUDGED_AFTER:
            result.too_recent += 1
            continue
        result.judged += 1
        if citizen is not None and utc_based(citizen.last_online) - joined >= STILL_PLAYING_AFTER:
            result.playing += 1
    return result


async def new_members(period: Period) -> list[Citizen]:
    return [
        citizen for citizen in await Citizen.all() if period.start <= utc_based(citizen.joined_at) < period.end
    ]
