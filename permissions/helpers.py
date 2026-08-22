from citizens.models import Citizen
from libs.discord_utils.users import get_member, get_members
from permissions.models import BasePermission, GroupPermission, Permission, PermissionException
from permissions.ui.list import permission_list_members, permission_list_namelayers


async def get_user_permissions(ign: str) -> list[Permission]:
    citizen = await Citizen.get_from_identifiers(ign, None)
    member = await get_member(citizen.user_id) if citizen and citizen.user_id else None

    permissions = []

    if member is not None:
        for role in member.roles:
            permissions.extend(
                await GroupPermission.filter(role_id=role.id).all()
            )

    permissions.extend(
        await PermissionException.filter(ign__iexact=ign).all()
    )

    permissions = prune_permissions(permissions, lambda p: p.namelayer)

    return [
        Permission(
            ign=ign,
            namelayer=p.namelayer,
            level=p.level
        )
        for p in permissions
    ]

async def get_namelayer_permissions(namelayer: str) -> list[Permission]:
    citizens = await Citizen.all()
    user_ids = [c.user_id for c in citizens if c.user_id is not None]
    members = await get_members(user_ids)
    role_map = {
        role.id: role
        for member in members
        for role in member.roles
    }
    citizen_map = {
        citizen.user_id: citizen
        for citizen in citizens
        if citizen.user_id is not None
    }

    permissions = await PermissionException.filter(namelayer__iexact=namelayer).all()
    group_permissions = await GroupPermission.filter(namelayer__iexact=namelayer).all()

    for gp in group_permissions:
        role = role_map.get(gp.role_id)
        if role is None:
            continue

        for member in role.members:
            citizen = citizen_map.get(member.id)
            if citizen is None:
                continue

            permissions.append(
                Permission(
                    namelayer=namelayer,
                    level=gp.level,
                    ign=citizen.in_game_name,
                )
            )

    permissions = prune_permissions(permissions, lambda p: p.ign)

    return [
        Permission(
            ign=p.ign,
            namelayer=namelayer,
            level=p.level
        )
        for p in permissions
    ]

def prune_permissions(permissions: list[BasePermission], key_select) -> list[BasePermission]:
    map = dict()
    for permission in permissions:
        key = key_select(permission)

        if key in map:
            old: BasePermission = map[key]

            map[key] = old if old.level >= permission.level else permission
        else:
            map[key] = permission

    return list(map.values())

async def user_permissions(ign: str):
    actual = await Permission.filter(ign__iexact=ign).all()
    target = await get_user_permissions(ign)
    return actual, target


async def user_permission_panel(ign: str, name: str) -> dict[str, object]:
    actual = await Permission.filter(ign__iexact=ign).all()
    target = await get_user_permissions(ign)

    return permission_list_namelayers(actual, target, name)

async def namelayer_permissions(namelayer: str):
    actual = await Permission.filter(namelayer__iexact=namelayer).all()
    target = await get_namelayer_permissions(namelayer)
    return actual, target

async def namelayer_permission_panel(namelayer: str) -> dict[str, object]:
    actual = await Permission.filter(namelayer__iexact=namelayer).all()
    target = await get_namelayer_permissions(namelayer)

    return permission_list_members(actual, target, namelayer)
