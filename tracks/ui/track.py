import discord

from libs.discord_utils.formatting import role_mention
from tracks.models import RoleTrack


def track_panel(track: RoleTrack):
    embed = discord.Embed(
        title=f"Track: {track.name}",
        description=" -> ".join(role_mention(role) for role in track.role_ids),
        color=discord.Color.blurple(),
    )
    embed.set_footer(text=f"{len(track.role_ids)} role(s)")
    return {
        "embed": embed,
    }
