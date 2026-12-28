from datetime import UTC, datetime
from enum import StrEnum

from tortoise import Model, fields

from libs.exceptions import BadRequestException


class Citizenship(StrEnum):
    PRIMARY_CITIZEN = "PRIMARY_CITIZEN"
    CITIZEN = "CITIZEN"
    RESIDENT = "RESIDENT"

    @property
    def display_name(self) -> str:
        return CITIZENSHIP_DISPLAY_NAMES[self]


CITIZENSHIP_DISPLAY_NAMES = {
    Citizenship.PRIMARY_CITIZEN: "Primary Azorian",
    Citizenship.CITIZEN: "Azorian",
    Citizenship.RESIDENT: "Resident",
}

# What people can apply for; primary is earned through activity.
APPLICATION_CITIZENSHIPS = (Citizenship.CITIZEN, Citizenship.RESIDENT)


class Citizen(Model):
    id = fields.IntField(primary_key=True)

    in_game_name = fields.CharField(max_length=255)
    user_id = fields.BigIntField(null=True)

    citizenship = fields.CharEnumField(Citizenship)

    joined_at = fields.DatetimeField(auto_now_add=True)
    last_online = fields.DatetimeField(auto_now_add=True)

    data = fields.JSONField(default=dict)

    # A lock stops decay from changing citizenship. locked_until None while locked means permanent.
    citizenship_locked = fields.BooleanField(default=False)
    citizenship_locked_until = fields.DatetimeField(null=True)

    def lock_active(self, now: datetime) -> bool:
        if not self.citizenship_locked:
            return False
        until = self.citizenship_locked_until
        return until is None or _as_utc(until) > now

    def set_lock(self, until: datetime | None, locked: bool = True) -> None:
        self.citizenship_locked = locked
        self.citizenship_locked_until = until if locked else None

    @property
    def recruitments(self) -> int:
        return int(self.data.get("recruitments", 0))

    @recruitments.setter
    def recruitments(self, value: int):
        self.data["recruitments"] = value


    @classmethod
    async def get_from_identifiers(cls, ign, user):
        if ign is None and user is None:
            raise BadRequestException("You must provide either IGN or a user.")

        citizen = None
        if ign:
            citizen = await Citizen.get_or_none(in_game_name=ign)
        if user:
            citizen = citizen or await Citizen.get_or_none(user_id=user.id)

        return citizen

    @classmethod
    async def find_by_name(cls, name: str) -> "Citizen | None":
        # In-game names are case-insensitive, and relayed names don't always match the stored casing.
        return await cls.filter(in_game_name__iexact=name).first()

    @classmethod
    async def get_ign_from_user(cls, user):
        if user is None:
            return None

        citizen = await Citizen.get_or_none(user_id=user.id)
        if citizen is None:
            return None
        return citizen.in_game_name

    class Meta:
        table = "citizens"
        ordering = ("in_game_name",)


class CitizenActivity(Model):
    """A UTC day on which a citizen was seen on a snitch."""

    id = fields.IntField(primary_key=True)
    citizen = fields.ForeignKeyField("models.Citizen", related_name="activity", on_delete=fields.CASCADE)
    day = fields.DateField(index=True)

    class Meta:
        table = "citizen_activity"
        unique_together = (("citizen", "day"),)


class CitizenCount(Model):
    """How many citizens there were of each kind on a UTC day."""

    id = fields.IntField(primary_key=True)
    day = fields.DateField(unique=True)
    primaries = fields.IntField()
    azorians = fields.IntField()  # without the primaries
    residents = fields.IntField()

    class Meta:
        table = "citizen_counts"


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)
