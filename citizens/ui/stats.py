from collections.abc import Sequence
from datetime import UTC, datetime

import discord

from citizens import settings as citizen_settings
from citizens.helpers import citizenship_role_id
from citizens.models import Citizenship
from citizens.period import Period, day_text
from citizens.stats import (
    ACTIVITY_SINCE,
    CountStats,
    average_per_day,
    count_stats,
    most_active,
    new_members,
    retention,
    unique_seen,
)
from farms.stats import ranked_completions
from libs.discord_utils.formatting import citizen_label, citizen_mention, role_mention
from registration.leaderboard import ranked_recruiters

TOP = 3


async def citizen_stats_panel(period: Period, now: datetime | None = None) -> dict[str, object]:
    now = now or datetime.now(UTC)
    today = now.date()
    joined = await new_members(period)
    still_playing = retention([(citizen.joined_at, citizen) for citizen in joined], now)

    lines = [*_count_lines(await count_stats(period, today)), ""]
    lines.append(f"**Seen in total:** {_unique_text(period, await unique_seen(period))}")
    lines.append(f"**Seen per day:** {_average_text(period, await average_per_day(period, today))}")
    lines.append(f"**New members:** {len(joined)}")
    if still_playing.text:
        lines.append(f"**Still playing after a week:** {still_playing.text}")
    if note := still_playing.note("new member", "new members"):
        lines.append(note)

    embed = discord.Embed(
        title=f"Citizen Stats · {period.title}", description="\n".join(lines), color=discord.Color.gold()
    )
    active = [(citizen_label(citizen), days) for citizen, days in await most_active(period, TOP)]
    recruiters = await _mentioned((await ranked_recruiters(period.start, period.end))[:TOP])
    farmers = await _mentioned(
        (await ranked_completions(int(period.start.timestamp()), int(period.end.timestamp())))[:TOP]
    )
    recorded = period.last >= ACTIVITY_SINCE
    embed.add_field(name="Most active", value=_top(active, "day") if recorded else "Not recorded")
    embed.add_field(name="Top recruiters", value=_top(recruiters, "recruit"))
    embed.add_field(name="Top farmers", value=_top(farmers, "farm"))
    return {"embed": embed}


def _count_lines(stats: CountStats | None) -> list[str]:
    names = {
        citizenship: _role(citizenship_role_id(citizenship), citizenship.display_name) for citizenship in Citizenship
    }
    if stats is None:
        return ["Members per role: not recorded"]

    changes = stats.changes
    member = _role(citizen_settings.MEMBER_ROLE.value, "Members")
    lines = [_count_line(member, sum(stats.counts.values()), sum(changes.values()) if changes else None)]
    lines += [
        _count_line(names[citizenship], stats.counts[citizenship], changes[citizenship] if changes else None)
        for citizenship in Citizenship
    ]
    if changes is None:
        lines.append("-# Changes per role are not recorded for this period.")
    elif stats.since is not None:
        lines.append(f"-# Changes are since {day_text(stats.since)}, when recording started.")
    return lines


def _count_line(name: str, count: int, change: int | None) -> str:
    if change is None:
        return f"{name} **{count}**"
    sign = "+" if change > 0 else "−" if change < 0 else "±"
    return f"{name} **{count}** ({sign}{abs(change)})"


def _role(role_id: int | None, name: str) -> str:
    return role_mention(role_id) if role_id is not None else name


def _unique_text(period: Period, people: int) -> str:
    if period.last < ACTIVITY_SINCE:
        return "not recorded"
    return f"{people} different {'person' if people == 1 else 'people'}{_since_text(period)}"


def _average_text(period: Period, average: float | None) -> str:
    if period.last < ACTIVITY_SINCE:
        return "not recorded"
    if average is None:
        return "no full day yet"
    return f"{average:.1f} people on average{_since_text(period)}"


def _since_text(period: Period) -> str:
    return f" (since {day_text(ACTIVITY_SINCE)})" if period.first < ACTIVITY_SINCE else ""


async def _mentioned(rows: Sequence[tuple[str, int]]) -> list[tuple[str, int]]:
    return [(discord.utils.escape_markdown(await citizen_mention(name)), count) for name, count in rows]


def _top(rows: Sequence[tuple[str, int]], unit: str) -> str:
    lines = [f"{rank}. {name}, {count} {unit}{'' if count == 1 else 's'}" for rank, (name, count) in enumerate(rows, 1)]
    return "\n".join(lines) or "Nobody"
