import discord

from libs.discord_utils.formatting import role_mention
from libs.ui.paginated import paginated_panel

TRACKS_PAGE_SIZE = 10

def track_list_panel(tracks):
    if not tracks:
        embed = discord.Embed(
            title="Role Tracks",
            description="No role tracks configured.",
            color=discord.Color.blurple(),
        )
        return {
            "embed": embed,
            "content": None,
        }

    pages = []
    page_count = ((len(tracks) - 1) // TRACKS_PAGE_SIZE) + 1
    for index in range(0, len(tracks), TRACKS_PAGE_SIZE):
        page_tracks = tracks[index: index + TRACKS_PAGE_SIZE]
        page = (index // TRACKS_PAGE_SIZE) + 1
        embed = discord.Embed(title="Role Tracks", color=discord.Color.blurple())
        for track in page_tracks:
            embed.add_field(
                name=track.name,
                value=_role_id_track_line(track.role_ids),
                inline=False,
            )
        embed.set_footer(text=f"{len(tracks)} track(s) - Page {page}/{page_count}")
        pages.append(embed)

    return paginated_panel(pages)


def _role_id_track_line(role_ids: list[int]) -> str:
    return " -> ".join(role_mention(role_id) for role_id in role_ids)
