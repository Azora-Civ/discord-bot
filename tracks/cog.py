from typing import TYPE_CHECKING

import discord_utils
from discord_utils import Member, app_commands
from discord_utils.ext import commands

import config as cfg
from libs.exceptions import BadRequestException
from tracks.autocomplete import track_autocomplete
from tracks.commands import manage
from tracks.models import RoleTrack

if TYPE_CHECKING:
    from main import RoyalSteward


class TracksCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot
        self.service = bot.services.tracks

    root_group = app_commands.Group(
        name="track",
        description="Commands for managing ordered role tracks.",
    )

    @root_group.command(
        name="set",
        description="[ADMIN] Set the ordered roles in a track.",
    )
    @app_commands.default_permissions(administrator=True)
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.autocomplete(name=track_autocomplete)
    async def set(
        self,
        interaction: discord_utils.Interaction,
        name: str,
        role_1: discord_utils.Role,
        role_2: discord_utils.Role | None = None,
        role_3: discord_utils.Role | None = None,
        role_4: discord_utils.Role | None = None,
        role_5: discord_utils.Role | None = None,
        role_6: discord_utils.Role | None = None,
        role_7: discord_utils.Role | None = None,
        role_8: discord_utils.Role | None = None,
        role_9: discord_utils.Role | None = None,
        role_10: discord_utils.Role | None = None,
    ) -> None:
        roles = [
            role
            for role in (role_1, role_2, role_3, role_4, role_5, role_6, role_7, role_8, role_9, role_10)
            if role
        ]
        await manage.set_track(self, interaction, name=name, roles=roles)

    list = app_commands.checks.has_permissions(administrator=True)(
        app_commands.default_permissions(administrator=True)(
            root_group.command(
                name="list",
                description="[ADMIN] List configured role tracks.",
            )(manage.list_tracks)
        )
    )

    promote = app_commands.autocomplete(name=track_autocomplete)(
        app_commands.checks.has_permissions(administrator=True)(
            app_commands.default_permissions(administrator=True)(
                root_group.command(
                    name="promote",
                    description="[ADMIN] Move a user to the next role in a track.",
                )(manage.promote)
            )
        )
    )

    demote = app_commands.autocomplete(name=track_autocomplete)(
        app_commands.checks.has_permissions(administrator=True)(
            app_commands.default_permissions(administrator=True)(
                root_group.command(
                    name="demote",
                    description="[ADMIN] Move a user to the previous role in a track.",
                )(manage.demote)
            )
        )
    )

    async def _track(self, name: str) -> RoleTrack:
        return await self.service.get_track(name)

    async def _set_member_track_role(
        self,
        user: Member,
        track: RoleTrack,
        target_index: int | None,
    ) -> bool:
        target_role_id = track.role_ids[target_index] if target_index is not None else None
        current_role_ids = {role.id for role in user.roles}
        track_role_ids = set(track.role_ids)
        roles_to_remove = [
            role for role in user.roles if role.id in track_role_ids and role.id != target_role_id
        ]
        role_to_add = (
            user.guild.get_role(target_role_id)
            if target_role_id is not None and target_role_id not in current_role_ids
            else None
        )

        if target_role_id is not None and user.guild.get_role(target_role_id) is None:
            raise BadRequestException(f"Track `{track.name}` contains a deleted role: {target_role_id}.")

        if roles_to_remove:
            await user.remove_roles(*roles_to_remove, reason=f"Role track {track.name}")
        if role_to_add is not None:
            await user.add_roles(role_to_add, reason=f"Role track {track.name}")

        return bool(roles_to_remove or role_to_add)


async def setup(bot: "RoyalSteward"):
    await bot.add_cog(TracksCog(bot), guild=cfg.GUILD)
