from dataclasses import dataclass
from enum import StrEnum

from tortoise import Model, fields

from citizens.models import Citizenship


@dataclass
class Duchy:
    name: str
    mention: str | None
    emoji: str | None


class RegistrationStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class Recruitment(Model):
    """One accepted registration credited to its recruiter."""

    id = fields.IntField(pk=True)
    recruiter = fields.ForeignKeyField("models.Citizen", related_name="recruits", on_delete=fields.CASCADE)
    # The name alone would lose them after a rename. None if they were removed.
    recruit = fields.ForeignKeyField(
        "models.Citizen", related_name="recruited_in", null=True, on_delete=fields.SET_NULL
    )
    recruit_name = fields.CharField(max_length=255)
    recruited_at = fields.BigIntField(index=True)

    class Meta:
        table = "recruitments"


class Registration(Model):
    id = fields.IntField(pk=True)
    poster_id = fields.BigIntField()
    is_for_self = fields.BooleanField()
    citizenship_type = fields.CharEnumField(Citizenship, default=Citizenship.CITIZEN)
    in_game_name = fields.CharField(max_length=255, default="")
    data = fields.JSONField(default=dict)
    status = fields.CharEnumField(RegistrationStatus, default=RegistrationStatus.PENDING)

    class Meta:
        table = "registrations"
        ordering = ("id",)

    @property
    def about(self) -> str:
        return self.data.get("about", None)

    @about.setter
    def about(self, value: str):
        self.data["about"] = value

    @property
    def duchy_name(self) -> str:
        return self.data.get("duchy_name", None)

    @duchy_name.setter
    def duchy_name(self, value: str):
        self.data["duchy_name"] = value

    @property
    def duchy_mention(self) -> str:
        return self.data.get("duchy_mention", None)

    @duchy_mention.setter
    def duchy_mention(self, value: str):
        self.data["duchy_mention"] = value

    @property
    def duchy_emoji(self) -> str:
        return self.data.get("duchy_emoji", None)

    @duchy_emoji.setter
    def duchy_emoji(self, value: str):
        self.data["duchy_emoji"] = value

    @property
    def snitch_hit(self) -> bool:
        return bool(self.data.get("snitch_hit", False))

    @snitch_hit.setter
    def snitch_hit(self, value: bool):
        self.data["snitch_hit"] = value

    @property
    def thread_id(self) -> int | None:
        result = self.data.get("thread_id", None)
        return int(result) if result else None

    @thread_id.setter
    def thread_id(self, value: int):
        self.data["thread_id"] = value

    @property
    def message_id(self) -> int | None:
        result = self.data.get("message_id", None)
        return int(result) if result else None

    @message_id.setter
    def message_id(self, value: int):
        self.data["message_id"] = value

    @property
    def recruiter_message_id(self) -> int | None:
        result = self.data.get("recruiter_message_id", None)
        return int(result) if result else None

    @recruiter_message_id.setter
    def recruiter_message_id(self, value: int):
        self.data["recruiter_message_id"] = value

    @property
    def recruiter_citizen_id(self) -> int | None:
        result = self.data.get("recruiter_citizen_id", None)
        return int(result) if result else None

    @recruiter_citizen_id.setter
    def recruiter_citizen_id(self, value: int):
        self.data["recruiter_citizen_id"] = value
