from enum import StrEnum

from tortoise import Model, fields
from tortoise.signals import pre_save, post_delete

from exceptions import BadRequestException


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


@pre_save(Citizen)
async def citizen_pre_save(sender, instance: Citizen, using_db, update_fields):
    from citizens.sync_citizen_discord import sync_citizen_member

    if update_fields is not None and set(update_fields) <= {"last_online", "recruitments"}:
        return

    # ===== IGN =====
    if not instance.in_game_name:
        raise BadRequestException("In-game name cannot be empty.")

    instance.in_game_name = instance.in_game_name.strip()
    other_citizen = await Citizen.get_or_none(in_game_name=instance.in_game_name)
    if other_citizen is not None and other_citizen.id != instance.id:
        raise BadRequestException("That in-game name already belongs to another citizen.")

    # ===== User ID =====
    other_citizen = await Citizen.get_or_none(user_id=instance.user_id) if instance.user_id is not None else None
    if other_citizen is not None and other_citizen.id != instance.id:
        raise BadRequestException("That Discord user already belongs to another citizen.")

    # ===== Update Roles =====
    old_citizen = await Citizen.get_or_none(id=instance.id) if instance.user_id is not None else None
    is_create = old_citizen is None
    await sync_citizen_member(instance.user_id, instance.citizenship, sync_nickname=is_create)
    if not is_create and old_citizen.user_id != instance.user_id:
        await sync_citizen_member(old_citizen.user_id, None, sync_nickname=False)


@post_delete(Citizen)
async def citizen_post_delete(sender, instance: Citizen, using_db):
    from citizens.sync_citizen_discord import sync_citizen_member

    if instance.user_id is None:
        return

    await sync_citizen_member(instance.user_id, None, sync_nickname=False)
