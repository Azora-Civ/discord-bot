from datetime import UTC, datetime

import discord

from citizens.models import Citizen
from discord_utils.formatting import relative_time, citizen_mention
from libs.ui.paginated_view import PaginationView

PAGE_SIZE = 15


def citizen_list_panel(
    citizens: list[Citizen],
    *,
    ign_filter: str | None = None,
    last_online_since: int | None = None,
    last_online_until: int | None = None,
    has_discord: bool | None = None,
    author_id: int | None = None,
) -> dict[str, object]:
    if not citizens:
        embed = discord.Embed(
            title="Citizens",
            description="No citizens found.",
            color=discord.Color.gold(),
        )
        footer = _filter_footer(
            ign_filter=ign_filter,
            last_online_since=last_online_since,
            last_online_until=last_online_until,
            has_discord=has_discord,
        )
        if footer:
            embed.set_footer(text=footer)
        return {"embed": embed}

    pages = []
    for index in range(0, len(citizens), PAGE_SIZE):
        chunk = citizens[index : index + PAGE_SIZE]
        lines = [_citizen_line(citizen) for citizen in chunk]
        embed = discord.Embed(
            title="Citizens",
            description="\n".join(lines),
            color=discord.Color.gold(),
        )
        embed.set_footer(
            text=_footer(
                total=len(citizens),
                page=(index // PAGE_SIZE) + 1,
                pages=((len(citizens) - 1) // PAGE_SIZE) + 1,
                ign_filter=ign_filter,
                last_online_since=last_online_since,
                last_online_until=last_online_until,
                has_discord=has_discord,
            )
        )
        pages.append(embed)

    if len(pages) == 1:
        return {"embed": pages[0]}

    view = PaginationView(pages, author_id=author_id)
    return {"embed": pages[0], "view": view}


def _citizen_line(citizen: Citizen) -> str:
    discord_name = citizen_mention(citizen)
    return (
        f"**{discord.utils.escape_markdown(citizen.in_game_name)}** - {citizen.citizenship.value} - "
        f"{discord_name} - last online {relative_time(citizen.last_online)}"
    )

def _footer(
    *,
    total: int,
    page: int,
    pages: int,
    ign_filter: str | None,
    last_online_since: int | None,
    last_online_until: int | None,
    has_discord: bool | None,
) -> str:
    text = f"{total} result(s) - Page {page}/{pages}"
    footer = _filter_footer(
        ign_filter=ign_filter,
        last_online_since=last_online_since,
        last_online_until=last_online_until,
        has_discord=has_discord,
    )
    if footer:
        text += f" - {footer}"
    return text


def _filter_footer(
    *,
    ign_filter: str | None,
    last_online_since: int | None,
    last_online_until: int | None,
    has_discord: bool | None,
) -> str:
    filters = []
    if ign_filter:
        filters.append(f"IGN: {ign_filter}")
    if last_online_since is not None or last_online_until is not None:
        since = f"since {last_online_since} days ago" if last_online_since is not None else ""
        until = f"until {last_online_until} days ago" if last_online_until is not None else ""
        filters.append(f"Last online {' '.join(x for x in (since, until) if x != '')}")
    if has_discord is not None:
        filters.append(f"Discord: {'linked' if has_discord else 'unlinked'}")
    return " | ".join(filters)
