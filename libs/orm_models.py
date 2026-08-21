from tortoise import fields
from tortoise.models import Model


class KeyValue(Model):
    key = fields.CharField(max_length=255, pk=True)
    value = fields.TextField()

    class Meta:
        table = "key_values"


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
