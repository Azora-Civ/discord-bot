from discord import Member

import globals
from libs.exceptions import BadRequestException
from tracks.models import RoleTrack


def current_track_index(track: RoleTrack, user: Member) -> int | None:
    role_ids = {role.id for role in user.roles}
    indexes = [index for index, role_id in enumerate(track.role_ids) if role_id in role_ids]
    return max(indexes) if indexes else None


async def set_member_track_role(
    user: Member,
    track: RoleTrack,
    target_index: int | None,
) -> bool:
    target_index = None if target_index < 0 else target_index

    guild = globals.guild

    target_role_id = track.role_ids[target_index] if target_index is not None else None
    current_role_ids = {role.id for role in user.roles}
    track_role_ids = set(track.role_ids)
    roles_to_remove = [
        role for role in user.roles if role.id in track_role_ids and role.id != target_role_id
    ]
    role_to_add = (
        guild.get_role(target_role_id)
        if target_role_id is not None and target_role_id not in current_role_ids
        else None
    )

    if target_role_id is not None and guild.get_role(target_role_id) is None:
        raise BadRequestException(f"Track `{track.name}` contains a deleted role: {target_role_id}.")

    if roles_to_remove:
        await user.remove_roles(*roles_to_remove, reason=f"Role track {track.name}")
    if role_to_add is not None:
        await user.add_roles(role_to_add, reason=f"Role track {track.name}")

    return bool(roles_to_remove or role_to_add)
