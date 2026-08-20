from enum import StrEnum

from tortoise import fields
from tortoise.models import Model




class KeyValue(Model):
    key = fields.CharField(max_length=255, pk=True)
    value = fields.TextField()

    class Meta:
        table = "key_values"


class Registration(Model):
    id = fields.IntField(pk=True)
    poster_id = fields.BigIntField()
    is_for_self = fields.BooleanField()
    citizenship_type = fields.CharField(max_length=64)
    in_game_name = fields.CharField(max_length=255)
    data = fields.JSONField(default=dict)
    status = fields.CharField(max_length=64, default="PENDING")

    class Meta:
        table = "registrations"
        ordering = ("id",)


class Permission(Model):
    id = fields.IntField(pk=True)
    ign = fields.CharField(max_length=255)
    namelayer = fields.CharField(max_length=255)
    level = fields.CharField(max_length=64)

    class Meta:
        table = "permissions"
        unique_together = (("ign", "namelayer"),)


class PermissionException(Model):
    id = fields.IntField(pk=True)
    ign = fields.CharField(max_length=255)
    namelayer = fields.CharField(max_length=255)
    level = fields.CharField(max_length=64)

    class Meta:
        table = "permission_exceptions"
        unique_together = (("ign", "namelayer"),)


class GroupPermission(Model):
    id = fields.IntField(pk=True)
    role_id = fields.BigIntField()
    namelayer = fields.CharField(max_length=255)
    level = fields.CharField(max_length=64)

    class Meta:
        table = "group_permissions"
        unique_together = (("role_id", "namelayer"),)


class RoleTrack(Model):
    id = fields.IntField(pk=True)
    name = fields.CharField(max_length=255, unique=True)

    class Meta:
        table = "role_tracks"
        ordering = ("name",)


class RoleTrackRole(Model):
    id = fields.IntField(pk=True)
    track_id = fields.IntField()
    role_id = fields.BigIntField()
    position = fields.IntField()

    class Meta:
        table = "role_track_roles"
        ordering = ("position",)
        unique_together = (("track_id", "role_id"), ("track_id", "position"))


class Farm(Model):
    id = fields.IntField(pk=True)
    name = fields.CharField(max_length=255, unique=True)
    posxyz = fields.CharField(max_length=255)
    regrow_time = fields.IntField()
    farm_time = fields.IntField()
    started_time = fields.BigIntField(null=True)
    finished_time = fields.BigIntField(null=True)
    additional_data = fields.JSONField(default=dict)

    class Meta:
        table = "farms"
        ordering = ("name",)
