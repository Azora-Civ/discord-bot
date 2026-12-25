import discord

from creative.models import CreativeAccess
from libs.discord_utils.formatting import discord_mention


def player_name(access: CreativeAccess) -> str:
    """A mention with the Minecraft name if the player is a known citizen, otherwise just the name."""
    name = discord.utils.escape_markdown(access.name)
    mention = discord_mention(access.citizen.user_id) if access.citizen else None
    return f"{mention} ({name})" if mention else f"**{name}**"
