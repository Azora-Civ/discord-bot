import discord_utils
from discord_utils import Member

from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.ui.paginated_panel import paginated_panel
from tracks.models import RoleTrack

TRACKS_PAGE_SIZE = 10


async def set_track(
    cog,
    interaction: discord_utils.Interaction,
    *,
    name: str,
    roles: list[discord_utils.Role],
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        if any(role.is_default() for role in roles):
            raise BadRequestException("A role track cannot contain @everyone.")
        if len({role.id for role in roles}) != len(roles):
            raise BadRequestException("A role can only appear once in a track.")

        track_name = name.strip()
        if not track_name:
            raise BadRequestException("Track name cannot be empty.")

        await cog.service.set(RoleTrack(name=track_name, role_ids=[role.id for role in roles]))

        await interaction.edit_original_response(
            content=None,
            embed=_track_embed(track_name, roles),
        )


async def list_tracks(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        tracks = sorted(await cog.service.list_tracks(), key=lambda track: track.name.casefold())
        if not tracks:
            embed = discord_utils.Embed(
                title="Role Tracks",
                description="No role tracks configured.",
                color=discord_utils.Color.blurple(),
            )
            await interaction.edit_original_response(content=None, embed=embed)
            return

        pages = []
        page_count = ((len(tracks) - 1) // TRACKS_PAGE_SIZE) + 1
        for index in range(0, len(tracks), TRACKS_PAGE_SIZE):
            page_tracks = tracks[index : index + TRACKS_PAGE_SIZE]
            page = (index // TRACKS_PAGE_SIZE) + 1
            embed = discord_utils.Embed(title="Role Tracks", color=discord_utils.Color.blurple())
            for track in page_tracks:
                embed.add_field(
                    name=track.name,
                    value=_role_id_track_line(interaction.guild, track.role_ids),
                    inline=False,
                )
            embed.set_footer(text=f"{len(tracks)} track(s) - Page {page}/{page_count}")
            pages.append(embed)

        msg = paginated_panel(pages)
        response = await interaction.edit_original_response(content=None, **msg)
        if view := msg.get("view"):
            view.message = response


async def promote(cog, interaction: discord_utils.Interaction, *, name: str, user: Member) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        track = await cog._track(name)
        current_index = _current_track_index(track, user)
        if current_index is None:
            target_index = 0
        else:
            target_index = min(current_index + 1, len(track.role_ids) - 1)

        changed = await cog._set_member_track_role(user, track, target_index)
        if not changed:
            await interaction.edit_original_response(
                content=None,
                embed=_movement_embed(
                    "Track Promotion",
                    f"{user.mention} is already at the top of `{track.name}`.",
                ),
            )
            return

        await interaction.edit_original_response(
            content=None,
            embed=_movement_embed(
                "Track Promotion",
                f"Promoted {user.mention} to <@&{track.role_ids[target_index]}> in `{track.name}`.",
            ),
        )


async def demote(cog, interaction: discord_utils.Interaction, *, name: str, user: Member) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        track = await cog._track(name)
        current_index = _current_track_index(track, user)
        if current_index is None:
            await interaction.edit_original_response(
                content=None,
                embed=_movement_embed("Track Demotion", f"{user.mention} is not on `{track.name}`."),
            )
            return

        target_index = current_index - 1 if current_index > 0 else None
        changed = await cog._set_member_track_role(user, track, target_index)
        if target_index is None:
            await interaction.edit_original_response(
                content=None,
                embed=_movement_embed("Track Demotion", f"Removed {user.mention} from `{track.name}`."),
            )
            return

        if not changed:
            await interaction.edit_original_response(
                content=None,
                embed=_movement_embed(
                    "Track Demotion",
                    f"{user.mention} is already at <@&{track.role_ids[target_index]}> in `{track.name}`.",
                ),
            )
            return

        await interaction.edit_original_response(
            content=None,
            embed=_movement_embed(
                "Track Demotion",
                f"Demoted {user.mention} to <@&{track.role_ids[target_index]}> in `{track.name}`.",
            ),
        )


def _current_track_index(track: RoleTrack, user: Member) -> int | None:
    role_ids = {role.id for role in user.roles}
    indexes = [index for index, role_id in enumerate(track.role_ids) if role_id in role_ids]
    return max(indexes) if indexes else None


def _track_embed(track_name: str, roles: list[discord_utils.Role]) -> discord_utils.Embed:
    embed = discord_utils.Embed(
        title=f"Track: {track_name}",
        description=" -> ".join(role.mention for role in roles),
        color=discord_utils.Color.blurple(),
    )
    embed.set_footer(text=f"{len(roles)} role(s)")
    return embed


def _role_id_track_line(guild: discord_utils.Guild | None, role_ids: list[int]) -> str:
    return " -> ".join(_role_mention(guild, role_id) for role_id in role_ids)


def _role_mention(guild: discord_utils.Guild | None, role_id: int) -> str:
    if guild is not None and guild.get_role(role_id) is None:
        return f"Deleted role ({role_id})"

    return f"<@&{role_id}>"


def _movement_embed(title: str, description: str) -> discord_utils.Embed:
    return discord_utils.Embed(
        title=title,
        description=description,
        color=discord_utils.Color.blurple(),
    )
