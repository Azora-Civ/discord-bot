import discord

from creative.access import AccessManager
from libs.discord_utils.formatting import relative_time
from libs.log_channel import lines_or_more

MAX_LINES = 15


def status_panel(manager: AccessManager) -> dict[str, object]:
    link = manager.link
    snapshot = manager.last_snapshot
    if link.connected:
        # Newer than last_snapshot if a sync has yet to run.
        snapshot = link.snapshot
        embed = discord.Embed(title="🟢 Creative server is online", color=discord.Color.green())
    else:
        embed = discord.Embed(title="🔴 Creative server is not connected", color=discord.Color.red())
        if not link.enabled:
            embed.description = "The link is off: `CREATIVE_LINK_TOKEN` is missing or the port is in use. See the log."

    if link.connected:
        names = [discord.utils.escape_markdown(name) for name in sorted(snapshot.online, key=str.casefold)]
        embed.add_field(name=f"Online ({len(names)})", value=_value(names) or "Nobody", inline=False)
    if snapshot is not None:
        embed.add_field(name="Plugin version", value=snapshot.version)
        embed.add_field(name="Last report", value=relative_time(snapshot.received_at))

    if problems := _problems(manager, snapshot):
        embed.add_field(name="⚠️ Needs attention", value=_value(problems), inline=False)
    return {"embed": embed}


def _problems(manager: AccessManager, snapshot) -> list[str]:
    problems = []
    if snapshot is not None:
        if not snapshot.whitelist_enabled:
            problems.append("The whitelist is off, so everyone can join.")
        if not snapshot.online_mode:
            problems.append("The server is in offline mode, so it can't recognise accounts.")
        problems += snapshot.problems
    problems += [
        f"<@{user_id}> has a role that gives access, but is not a citizen."
        for user_id in manager.role_problems.without_citizen
    ]
    problems += [
        f"<@{citizen.user_id}> has a role that gives access, but no Minecraft account is called "
        f"`{citizen.in_game_name}`."
        for citizen in manager.role_problems.without_account
    ]
    return problems


def _value(lines: list[str]) -> str:
    """Joins lines within Discord's 1024 character limit for a field."""
    limit = min(MAX_LINES, len(lines))
    while limit > 1 and len(lines_or_more(lines, limit)) > 1024:
        limit -= 1
    return lines_or_more(lines, limit)[:1024]
