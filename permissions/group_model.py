from dataclasses import dataclass

from permissions.models import PermissionLevel


@dataclass
class GroupPermission:
    role_id: int
    namelayer: str
    level: PermissionLevel

    id: int | None = None
