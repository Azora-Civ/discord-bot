from enum import StrEnum

from tortoise import Model, fields

from libs.exceptions import BadRequestException


class Citizenship(StrEnum):
    PRIMARY_CITIZEN = "PRIMARY_CITIZEN"
    SECONDARY_CITIZEN = "SECONDARY_CITIZEN"
    RESIDENT = "RESIDENT"

    @property
    def display_name(self):
        return self.name.replace("_", " ").title()


class Citizen(Model):
    id = fields.IntField(primary_key=True)

    in_game_name = fields.CharField(max_length=255)
    user_id = fields.BigIntField(null=True)

    citizenship = fields.CharEnumField(Citizenship)

    joined_at = fields.DatetimeField(auto_now_add=True)
    last_online = fields.DatetimeField(auto_now_add=True)

    data = fields.JSONField(default=dict)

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
