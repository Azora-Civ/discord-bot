from enum import IntEnum

from tortoise import Model, fields
from tortoise.signals import post_save

from libs.EnumNameField import EnumNameField


class PermissionLevel(IntEnum):
    DEFAULT = 0
    MEMBERS = 1
    MODS = 2
    ADMINS = 3
    OWNER = 4
    PRIMARY_OWNER = 5

class BasePermission(Model):
    id = fields.IntField(primary_key=True)
    namelayer = fields.CharField(max_length=255)
    level = EnumNameField(PermissionLevel)

    class Meta:
        abstract = True


class Permission(BasePermission):
    ign = fields.CharField(max_length=255)

    class Meta:
        table = "permissions"
        unique_together = (("ign", "namelayer"),)


class PermissionException(BasePermission):
    ign = fields.CharField(max_length=255)

    class Meta:
        table = "permission_exceptions"
        unique_together = (("ign", "namelayer"),)


class GroupPermission(BasePermission):
    role_id = fields.BigIntField()

    class Meta:
        table = "group_permissions"
        unique_together = (("role_id", "namelayer"),)


@post_save(Permission, PermissionException, GroupPermission)
async def post_save_perms(sender, instance: BasePermission, *args, **kwargs):
    if instance.level == PermissionLevel.DEFAULT:
        await instance.delete()
        return
