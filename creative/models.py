from enum import IntEnum

from tortoise import Model, fields

from libs.EnumNameField import EnumNameField


class Level(IntEnum):
    """What someone may do on the creative server, lowest first. The names are also used by the plugin."""

    REMOVED = 0
    SPECTATOR = 1
    BUILDER = 2
    MODERATOR = 3
    ADMIN = 4

    @property
    def display_name(self) -> str:
        return self.name.capitalize()


class CreativeAccess(Model):
    """A Minecraft account the bot has seen on the creative server or gives access to."""

    uuid = fields.CharField(max_length=36, primary_key=True)
    name = fields.CharField(max_length=255)

    citizen = fields.ForeignKeyField("models.Citizen", related_name="creative", null=True, on_delete=fields.SET_NULL)
    # The citizen's in-game name when the account was found; the account is looked up again if it is edited.
    citizen_name = fields.CharField(max_length=255, null=True)

    # Set with /creative access or in-game. Beats Discord roles; None means the roles decide.
    direct = EnumNameField(Level, null=True)
    # The last level the server confirmed. None if it never reported on this account.
    applied = EnumNameField(Level, null=True)

    class Meta:
        table = "creative_access"
        ordering = ("name",)
