import discord


def rerank_panel(title: str, description: str):
    embed = discord.Embed(
        title=title,
        description=description,
        color=discord.Color.blurple(),
    )
    return {
        "embed": embed,
        "content": None
    }