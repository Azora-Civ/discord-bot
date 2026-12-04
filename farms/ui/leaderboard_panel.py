import discord

LEADERBOARD_SIZE = 20
TITLE = "Farm Leaderboard"


def farm_leaderboard_panel(rows: list[tuple[str, int]], period: str, title: str = TITLE) -> dict[str, object]:
    """rows: every (player, finished farms) in the period, ranked best first. period reads like "in the last 30d"."""
    embed = discord.Embed(title=title, color=discord.Color.green())

    if not rows:
        embed.description = f"No finished farms {period}."
        return {"embed": embed}

    embed.description = "\n".join(
        f"`{rank:>2}.` **{discord.utils.escape_markdown(player)}** — {count}"
        for rank, (player, count) in enumerate(rows[:LEADERBOARD_SIZE], 1)
    )
    embed.set_footer(
        text=f"{sum(count for _, count in rows)} farm(s) finished {period} by {len(rows)} player(s)"
    )
    return {"embed": embed}
