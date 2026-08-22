import discord
from discord import Member, app_commands

from libs.discord_utils.formatting import role_mention
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from tracks.helpers import current_track_index, set_member_track_role
from tracks.models import RoleTrack
from tracks.ui.rerank import rerank_panel

async def rerank(interaction: discord.Interaction, name: str, user: Member, diff):
    track = await RoleTrack.get_or_none(name=name)
    if track is None:
        raise BadRequestException("Track not found")

    current_index = current_track_index(track, user)
    current_index = -1 if current_index is None else current_index
    target_index = current_index + diff
    target_index = min(target_index, len(track.role_ids) - 1)
    target_index = max(target_index, -1)

    await set_member_track_role(user, track, target_index)

    changed = current_index != target_index
    if changed:
        await user.remove_roles(track.role_ids)
        if target_index >= 0:
            await user.add_roles([track.role_ids[target_index]])

    title = "Track Demotion" if diff < 0 else "Track Promotion"
    description = f"{user.mention} is now at: {role_mention(track.role_ids[target_index])} of `{track.name}`." if target_index >= 0 else f"{user.mention} is now removed from `{track.name}`."
    await respond(
        interaction=interaction,
        ephemeral=False,
        edit_original=True,

        **rerank_panel(
            title,
            description
        ),
    )

@app_commands.checks.has_permissions(administrator=True)
@app_commands.default_permissions(administrator=True)
async def promote(interaction: discord.Interaction, *, name: str, user: Member) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        await rerank(interaction, name, user, 1)


@app_commands.checks.has_permissions(administrator=True)
@app_commands.default_permissions(administrator=True)
async def demote(interaction: discord.Interaction, *, name: str, user: Member) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        await rerank(interaction, name, user, -1)
