from creative.models import Level
from libs.settings import Kind, Setting

SECTION = "Creative"


def _roles(level: Level, description: str) -> Setting:
    return Setting(
        key=f"creative.{level.name.lower()}_role_ids",
        section=SECTION,
        label=f"{level.display_name} roles",
        kind=Kind.ROLE_LIST,
        description=description,
    )


LEVEL_ROLES = {
    Level.SPECTATOR: _roles(Level.SPECTATOR, "Citizens with these are whitelisted. The highest level from roles wins."),
    Level.BUILDER: _roles(Level.BUILDER, "Whitelisted, and in the `builders` group."),
    Level.MODERATOR: _roles(Level.MODERATOR, "In the `mods` group. Can use `/creative list` and `/creative status`."),
    Level.ADMIN: _roles(Level.ADMIN, "In the `admins` group. Can use every `/creative` command for everyone."),
}
MODS_CAN_SET = Setting(
    key="creative.mods_can_set",
    section=SECTION,
    label="Moderators can add people",
    kind=Kind.BOOL,
    description="Lets moderators use `/creative set` for spectators and builders.",
    default=True,
)
