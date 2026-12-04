import time
from enum import StrEnum

from tortoise import Model, fields

from farms.helpers import split_farm_name


class FarmState(StrEnum):
    UNKNOWN = "unknown"
    GROWING = "growing"
    BEING_FARMED = "being_farmed"
    FULLY_GROWN = "fully grown"

class FarmCompletion(Model):
    """One finished farm run, kept even if the farm is later deleted or renamed."""

    id = fields.IntField(pk=True)
    player = fields.CharField(max_length=64, index=True)
    farm_name = fields.CharField(max_length=255)
    finished_at = fields.BigIntField(index=True)

    class Meta:
        table = "farm_completions"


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

    def get_base(self):
        base, layer = split_farm_name(self.name)
        return base

    def get_layer(self):
        base, layer = split_farm_name(self.name)
        return layer or 1


    @property
    def info(self) -> str:
        return self.additional_data.get("info", None)

    @info.setter
    def info(self, value: str):
        self.additional_data["info"] = value

    @property
    def requirements(self) -> str:
        return self.additional_data.get("requirements", None)

    @requirements.setter
    def requirements(self, value: str):
        self.additional_data["requirements"] = value

    @property
    def last_user(self) -> str:
        return self.additional_data.get("last_farmed_by", None)

    @last_user.setter
    def last_user(self, value: str):
        self.additional_data["last_farmed_by"] = value

    def get_state(self) -> tuple[FarmState, int | None]:
        now = int(time.time())
        if self.started_time is None and self.finished_time is None:
            return FarmState.UNKNOWN, None
        # not yet or never finished
        if self.started_time is not None and (
            self.finished_time is None or self.started_time > self.finished_time
        ):
            # estimate times generously
            finished_at = self.started_time + (2 * self.farm_time)
            ready_at = finished_at + self.regrow_time

            if finished_at > now:
                return FarmState.BEING_FARMED, ready_at
            if ready_at < now:
                return FarmState.FULLY_GROWN, ready_at
            return FarmState.GROWING, ready_at

        if self.finished_time is not None:
            ready_at = self.finished_time + self.regrow_time

            if ready_at < now:
                return FarmState.FULLY_GROWN, ready_at
            return FarmState.GROWING, ready_at

        return FarmState.UNKNOWN, None
