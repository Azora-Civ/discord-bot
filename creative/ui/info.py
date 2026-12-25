import discord

from creative.access import AccessManager
from creative.models import Level
from libs.log_channel import lines_or_more

ADDRESS = "azora.spicon.dev"


def info_panel(manager: AccessManager, level: Level, is_discord_admin: bool) -> dict[str, object]:
    connected = manager.link.connected
    # The link's own snapshot is newer if a sync has yet to run.
    snapshot = manager.link.snapshot if connected else manager.last_snapshot

    embed = discord.Embed(
        title="Creative server",
        description="🟢 Online" if connected else "🔴 Offline",
        color=discord.Color.green() if connected else discord.Color.red(),
    )
    embed.add_field(name="IP", value=f"`{ADDRESS}`")
    level_name = "None" if level == Level.REMOVED else level.display_name
    if is_discord_admin and level != Level.ADMIN:
        level_name += " (all commands, as Discord administrator)"
    embed.add_field(name="Your permission level", value=level_name)

    if connected:
        names = [discord.utils.escape_markdown(name) for name in sorted(snapshot.online, key=str.casefold)]
        # A field holds 1024 characters, and a name is at most 32 when escaped.
        embed.add_field(name=f"Players online ({len(names)})", value=lines_or_more(names, 25) or "Nobody", inline=False)
    if snapshot is not None:
        # Discord shows the timestamp in the footer, in the reader's own time zone.
        embed.set_footer(text=f"Version {snapshot.version} • Last update")
        embed.timestamp = snapshot.received_at
    return {"embed": embed}
