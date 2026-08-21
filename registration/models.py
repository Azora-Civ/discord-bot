from enum import StrEnum

from tortoise import Model, fields

from citizens.models import Citizenship


class RegistrationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class Registration(Model):
    id = fields.IntField(pk=True)
    poster_id = fields.BigIntField()
    is_for_self = fields.BooleanField()
    citizenship_type = fields.CharEnumField(Citizenship, default=Citizenship.PRIMARY_CITIZEN)
    in_game_name = fields.CharField(max_length=255, default="")
    data = fields.JSONField(default=dict)
    status = fields.CharEnumField(RegistrationStatus, default=RegistrationStatus.PENDING)

    class Meta:
        table = "registrations"
        ordering = ("id",)
