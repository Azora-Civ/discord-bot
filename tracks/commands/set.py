import discord
from discord import app_commands

from libs.discord_utils.formatting import role_mention
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.log_channel import report
from tracks.autocomplete import track_autocomplete
from tracks.models import RoleTrack
from tracks.ui.track import track_panel


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.autocomplete(name=track_autocomplete)
async def set_track(
    interaction: discord.Interaction,
    name: str,
    role_1: discord.Role,
    role_2: discord.Role | None = None,
    role_3: discord.Role | None = None,
    role_4: discord.Role | None = None,
    role_5: discord.Role | None = None,
    role_6: discord.Role | None = None,
    role_7: discord.Role | None = None,
    role_8: discord.Role | None = None,
    role_9: discord.Role | None = None,
    role_10: discord.Role | None = None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        roles = [
            role
            for role in (role_1, role_2, role_3, role_4, role_5, role_6, role_7, role_8, role_9, role_10)
            if role
        ]

        if any(role.is_default() for role in roles):
            raise BadRequestException("A role track cannot contain @everyone.")
        if len({role.id for role in roles}) != len(roles):
            raise BadRequestException("A role can only appear once in a track.")

        track_name = name.strip()
        if not track_name:
            raise BadRequestException("Track name cannot be empty.")

        track, _ = await RoleTrack.get_or_create(name=track_name)
        track.role_ids = [role.id for role in roles]
        await track.save(update_fields=["role_ids"])
        report(
            "Track set",
            f"`{track.name}`: " + " → ".join(role_mention(role_id) for role_id in track.role_ids),
            actor=interaction.user,
        )

        await respond(
            interaction=interaction,
            edit_original=True,
            ephemeral=False,

            **track_panel(track),
        )
