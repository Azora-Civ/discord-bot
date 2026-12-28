"""The extra fields of /citizens view: activity, farming, recruiting and access."""

from datetime import UTC, datetime

import discord

from citizens.models import Citizen
from citizens.stats import days_seen, retention
from creative.access import manager as creative
from creative.models import CreativeAccess, Level
from farms.stats import player_farms
from libs.discord_utils.formatting import citizen_label, relative_time
from libs.discord_utils.users import get_member, is_citizen_mod
from libs.leaderboards import month_start
from macros.access import Unavailable, is_macros_mod, refusal
from macros.models import MacroKey
from registration.models import Recruitment

ACTIVITY_DAYS = 14


async def add_details(
    interaction: discord.Interaction, embed: discord.Embed, citizen: Citizen, *, public: bool
) -> None:
    now = datetime.now(UTC)
    seen = await days_seen(citizen, now.date(), ACTIVITY_DAYS)
    strip = "".join("🟩" if day else "⬛" for day in seen)
    embed.add_field(
        name=f"Last {ACTIVITY_DAYS} days", value=f"{strip}\nSeen on {sum(seen)} of {ACTIVITY_DAYS} days", inline=False
    )
    embed.add_field(name="Farming", value=await _farming(citizen, now), inline=False)
    embed.add_field(name="Recruiting", value=await _recruiting(citizen, now), inline=False)
    # Everyone in the channel sees a public reply, whatever the one who asked may know.
    if not public and (access := await access_lines(interaction, citizen)):
        embed.add_field(name="Access", value="\n".join(access), inline=False)


async def _farming(citizen: Citizen, now: datetime) -> str:
    farms = await player_farms(citizen.in_game_name, int(month_start(now).timestamp()))
    rank = f" (#{farms.rank})" if farms.rank is not None else ""
    return f"This month: {farms.recent}{rank}\nTotal: {farms.total}"


async def _recruiting(citizen: Citizen, now: datetime) -> str:
    lines = []
    joined_through = Recruitment.filter(recruit_id=citizen.id).order_by("-recruited_at")
    own = await joined_through.prefetch_related("recruiter").first()
    if own is not None:
        lines.append(f"Recruited by {citizen_label(own.recruiter)}")
    lines.append(f"Recruits: {citizen.recruitments}")

    recruits = await Recruitment.filter(recruiter_id=citizen.id).prefetch_related("recruit")
    still_playing = retention(
        [
            (row.recruit.joined_at if row.recruit else datetime.fromtimestamp(row.recruited_at, UTC), row.recruit)
            for row in recruits
        ],
        now,
    )
    if still_playing.text:
        lines.append(f"Still playing after a week: {still_playing.text}")
    if note := still_playing.note("recruit", "recruits"):
        lines.append(note)
    return "\n".join(lines)


async def access_lines(interaction: discord.Interaction, citizen: Citizen) -> list[str]:
    """What the viewer may know: everything about themselves, and mods about everyone."""
    may_see_all = citizen.user_id == interaction.user.id or await is_citizen_mod(interaction)
    lines = []
    if may_see_all or await creative.level_of_user(interaction.user) >= Level.MODERATOR:
        lines.append(f"Creative: {await _creative(citizen)}")
    if may_see_all or is_macros_mod(interaction):
        lines.append(f"Macros: {await _macros(citizen)}")
    return lines


async def _creative(citizen: Citizen) -> str:
    access = await CreativeAccess.filter(citizen_id=citizen.id).prefetch_related("citizen").first()
    if access is not None:
        level, direct = creative.level(access), access.direct is not None
    else:
        try:
            member = await get_member(citizen.user_id) if citizen.user_id is not None else None
        except discord.HTTPException:
            return "unknown"
        level, direct = creative.level_from_roles(member), False
    if level == Level.REMOVED:
        return "no access (set directly)" if direct else "no access"
    return f"{level.display_name} ({'set directly' if direct else 'from roles'})"


async def _macros(citizen: Citizen) -> str:
    try:
        if await refusal(citizen) is not None:
            return "no access"
    except Unavailable:
        return "unknown"
    key = await MacroKey.filter(citizen_id=citizen.id).order_by("-last_used").first()
    if key is None:
        return "has access, not signed in"
    return f"{key.version or 'nothing installed'}, last used {relative_time(key.last_used)}"
