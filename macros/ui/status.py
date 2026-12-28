from collections import Counter
from datetime import UTC, datetime, timedelta

import discord

from libs.discord_utils.formatting import citizen_label, relative_time, utc_based
from libs.discord_utils.messages import respond
from libs.interactions import try_accept
from libs.ui.paginated import paginated_panel
from macros.manager import manager, people_with_role
from macros.mirror import CHANNELS
from macros.models import MacroKey

RECENT = 10
PER_PAGE = 20
ACTIVE = timedelta(days=7)


def latest_per_person(keys: list[MacroKey]) -> list[MacroKey]:
    """The most recently used key of each citizen. `keys` has the most recently used first."""
    found: dict[int, MacroKey] = {}
    for key in keys:
        found.setdefault(key.citizen_id, key)
    return list(found.values())


def status_panel(keys: list[MacroKey]) -> dict[str, object]:
    people = latest_per_person(keys)
    now = datetime.now(UTC)
    active = sum(now - utc_based(key.last_used) < ACTIVE for key in people)
    versions = Counter(key.version or "nothing installed" for key in people)

    embed = discord.Embed(title="Macros", colour=discord.Colour.blurple())
    embed.add_field(name="Versions", value=_versions(), inline=False)
    embed.add_field(
        name="People",
        value=f"{len(people)} signed in, {active} active in the last 7 days. {people_with_role()} have a macros role.",
        inline=False,
    )
    if people:
        counts = "\n".join(f"{version}: {count}" for version, count in versions.most_common(8))
        embed.add_field(name="Installed", value=counts, inline=False)
        embed.add_field(name="Last active", value="\n".join(map(_line, people[:RECENT])), inline=False)
        embed.set_footer(text="Active means they started the macros, not that they are running now.")
    panel: dict[str, object] = {"embed": embed}
    if len(people) > RECENT:
        panel["view"] = FullListView(people)
    return panel


def _versions() -> str:
    if not manager.enabled:
        return "Off: `MACROS_GITHUB_TOKEN` is not set."
    lines = []
    for channel in CHANNELS:
        release = manager.mirror.latest(channel)
        lines.append(f"{channel.capitalize()}: **{release.version if release else 'none'}**")
    checked = manager.mirror.last_check
    lines.append(f"GitHub checked {relative_time(checked)}" if checked else "GitHub not checked yet")
    if manager.mirror.problem:
        lines.append(f"⚠️ {manager.mirror.problem}")
    if not manager.api.running:
        lines.append("⚠️ The API is off, so nobody can sign in or update.")
    return "\n".join(lines)


def _line(key: MacroKey) -> str:
    return f"{citizen_label(key.citizen)} {key.version or '-'}, {relative_time(key.last_used)}"


class FullListView(discord.ui.View):
    def __init__(self, people: list[MacroKey]):
        super().__init__(timeout=300)
        self.people = people

    @discord.ui.button(label="Show everyone", style=discord.ButtonStyle.secondary)
    async def show(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return
            pages = [
                discord.Embed(
                    title=f"Signed in to the macros ({len(self.people)})",
                    description="\n".join(map(_line, self.people[start:start + PER_PAGE])),
                    colour=discord.Colour.blurple(),
                )
                for start in range(0, len(self.people), PER_PAGE)
            ]
            await respond(interaction, **paginated_panel(pages))
