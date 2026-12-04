import json
from typing import Any

from tortoise import fields
from tortoise.models import Model


class KeyValue(Model):
    key = fields.CharField(max_length=255, pk=True)
    value = fields.TextField()

    class Meta:
        table = "key_values"

    @classmethod
    async def get_int(cls, key: str) -> int | None:
        result = await KeyValue.get_or_none(key=key)
        return int(result.value) if result is not None else None

    @classmethod
    async def set_int(cls, key: str, value: int) -> None:
        await cls.set_str(key, str(value))

    @classmethod
    async def get_str(cls, key: str) -> str | None:
        result = await KeyValue.get_or_none(key=key)
        return result.value if result is not None else None

    @classmethod
    async def set_str(cls, key: str, value: str) -> None:
        await KeyValue.update_or_create(defaults={"value": value}, key=key)

    @classmethod
    async def get_json(cls, key: str) -> Any:
        value = await cls.get_str(key)
        return json.loads(value) if value else None

    @classmethod
    async def set_json(cls, key: str, value: Any) -> None:
        await cls.set_str(key, json.dumps(value))
