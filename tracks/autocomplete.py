import discord_utils
from discord_utils import app_commands

from libs.autocomplete import choices


async def track_autocomplete(
    interaction: discord_utils.Interaction,
    current: str,
) -> list[app_commands.Choice[str]]:
    service = getattr(interaction.client, "track_service", None)
    tracks = await service.list_tracks() if service is not None else await interaction.client.db.role_tracks.fetch_all()
    return choices((track.name for track in tracks), current)
