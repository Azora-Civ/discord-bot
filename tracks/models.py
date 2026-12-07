from tortoise import Model, fields


class RoleTrack(Model):
    id = fields.IntField(pk=True)
    name = fields.CharField(max_length=255, unique=True)
    role_ids = fields.JSONField(default=list)

    class Meta:
        table = "role_tracks"
        ordering = ("name",)
