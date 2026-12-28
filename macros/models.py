from tortoise import Model, fields


class MacroKey(Model):
    """A signed-in Minecraft instance. The key itself is only on the player's PC."""

    id = fields.IntField(primary_key=True)
    citizen = fields.ForeignKeyField("models.Citizen", related_name="macro_keys", on_delete=fields.CASCADE)
    key_hash = fields.CharField(max_length=64, unique=True)
    account = fields.CharField(max_length=36)  # uuid of the Minecraft account, as run.js reported it

    created_at = fields.DatetimeField(auto_now_add=True)
    last_used = fields.DatetimeField(auto_now_add=True)
    version = fields.CharField(max_length=40, null=True)  # installed when it was last used

    class Meta:
        table = "macro_keys"
