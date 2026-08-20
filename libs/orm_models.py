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
