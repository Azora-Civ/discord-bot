from tortoise import fields
from tortoise.models import Model


class KeyValue(Model):
    key = fields.CharField(max_length=255, pk=True)
    value = fields.TextField()

    class Meta:
        table = "key_values"

    @classmethod
    async def get_int(cls, key: str) -> int:
        result = await KeyValue.get(key=key)
        return int(result.value) if result else -1

    @classmethod
    async def set_int(cls, key: str, value: int):
        record = KeyValue.get_or_none(key=key) or KeyValue(key=key)
        record.value = str(value)
        await record.save()

    @classmethod
    async def get_str(cls, key: str) -> str | None:
        result = await KeyValue.get(key=key)
        return result.value if result else None
