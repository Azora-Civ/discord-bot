import discord

from creative.models import CreativeAccess, Level
from creative.ui.names import player_name
from libs.ui.paginated import paginated_panel

PAGE_SIZE = 20
HEADINGS = {
    Level.ADMIN: "Admins",
    Level.MODERATOR: "Moderators",
    Level.BUILDER: "Builders",
    Level.SPECTATOR: "Spectators",
    Level.REMOVED: "Blocked",
}


def access_list_panel(entries: list[tuple[CreativeAccess, Level]]) -> dict[str, object]:
    # Someone without access is only worth showing if they were removed on purpose.
    shown = [(access, level) for access, level in entries if level != Level.REMOVED or access.direct is not None]
    shown.sort(key=lambda entry: (-entry[1], entry[0].name.casefold()))
    if not shown:
        return {"embed": _page("Nobody has access yet.")}

    pages = []
    for start in range(0, len(shown), PAGE_SIZE):
        lines = []
        heading = None
        for access, level in shown[start:start + PAGE_SIZE]:
            if level != heading:
                heading = level
                count = sum(1 for _, other in shown if other == level)
                lines.append(f"### {HEADINGS[level]} ({count})")
            lines.append(f"{player_name(access)} · {'from roles' if access.direct is None else 'set directly'}")
        page = _page("\n".join(lines))
        total = sum(1 for _, level in shown if level != Level.REMOVED)
        page.set_footer(text=f"{total} people have access")
        pages.append(page)
    return paginated_panel(pages)


def _page(description: str) -> discord.Embed:
    return discord.Embed(title="Creative access", description=description, color=discord.Color.gold())
