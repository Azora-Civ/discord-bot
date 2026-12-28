import re

from libs.settings import Kind, Setting

SECTION = "Macros"


def _group(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", value):
        raise ValueError("Sign-in group must be one CivMC group name (letters, digits, _ and -).")
    return value


USER_ROLES = Setting(
    key="macros.user_role_ids",
    section=SECTION,
    label="Roles that can use the macros",
    kind=Kind.ROLE_LIST,
    description="Citizens with any of these can sign in and get updates. Without any role set, nobody can. "
    "Don't use the citizenship roles to keep someone out: the bot gives those back every day.",
)
MOD_ROLES = Setting(
    key="macros.mod_role_ids",
    section=SECTION,
    label="Macros mod roles",
    kind=Kind.ROLE_LIST,
    description="Can use `/macros status` and reset other people's sign-ins. Admins always can.",
)
API_ENABLED = Setting(
    key="macros.api_enabled",
    section=SECTION,
    label="Sign-ins and updates",
    kind=Kind.BOOL,
    description="Turn off to close the macros API, for example during an attack. Installed macros keep working.",
    default=True,
)
SIGN_IN_GROUP = Setting(
    key="macros.sign_in_group",
    section=SECTION,
    label="Sign-in group",
    kind=Kind.TEXT,
    description="CivMC group in which the macros say the sign-in code. Kira must relay it to this Discord server.",
    default="AzoraFarms",
    normalize=_group,
)
UPDATES_CHANNEL = Setting(
    key="macros.updates_channel_id",
    section=SECTION,
    label="Macros updates channel",
    kind=Kind.TEXT_CHANNEL,
    description="New releases and betas are posted here with their description. Can be a thread.",
    allow_threads=True,
)
