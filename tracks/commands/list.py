import discord

from discord_utils.messages import respond
from libs.interactions import try_accept
from tracks.ui.track_list import track_list_panel


async def list_tracks(cog, interaction: discord.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        tracks = sorted(await cog.service.list_tracks(), key=lambda track: track.name.casefold())

        msg = track_list_panel(tracks)

        await respond(
            interaction=interaction,
            edit_original=True,
            ephemeral=True,

            **msg
        )
