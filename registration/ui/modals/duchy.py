import json
import re
from dataclasses import asdict

import discord_utils

import config as cfg
from libs.interactions import try_accept
from libs.orm_models import KeyValue
from registration.duchy import Duchy

MAX_DUCHY_OPTIONS = 25
ROLE_MENTION_RE = re.compile(r"^<@&(?P<id>\d+)>$")


async def get_duchies() -> list[Duchy]:
    item = await KeyValue.get_or_none(key=cfg.REGISTRATION_DUCHY_KEY)
    duchies_json = item.value if item else None

    if duchies_json:
        duchies = [Duchy(**duchy) for duchy in json.loads(duchies_json)]
    else:
        duchies = []

    return duchies


async def registration_duchy_modal():
    duchies = await get_duchies()

    return RegistrationDuchyModal(duchies)


class RegistrationDuchyModal(discord_utils.ui.Modal, title="Duchy Entry"):
    def __init__(self, duchies: list[Duchy], **kwargs):
        discord_utils.ui.Modal.__init__(self, **kwargs)

        self.duchies.default = _encode(duchies)

    duchies = discord_utils.ui.TextInput(
        label="Duchies and Cities",
        placeholder="Name | Role id | Emoji",
        style=discord_utils.TextStyle.paragraph,
        required=False,
        max_length=4000,
    )

    async def on_submit(self, interaction: discord_utils.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            duchies, errors = _decode(self.duchies.value)
            errors.extend(_validate(duchies, interaction.guild))

            if errors:
                await interaction.response.send_message(
                    "Could not update duchies:\n" + "\n".join(f"- {error}" for error in errors),
                    ephemeral=True,
                )
                return

            await KeyValue.update_or_create(
                defaults={"value": json.dumps([asdict(duchy) for duchy in duchies])},
                key=cfg.REGISTRATION_DUCHY_KEY,
            )

            await interaction.response.send_message(
                f"Updated {len(duchies)} duchies/cities.",
                ephemeral=True,
            )


def _encode(duchies: list[Duchy]) -> str:
    return "\n".join(f"{duchy.name} | {duchy.mention} | {duchy.emoji}" for duchy in duchies)


def _decode(duchies: str) -> tuple[list[Duchy], list[str]]:
    decoded: list[Duchy] = []
    errors: list[str] = []

    for line_number, raw_line in enumerate(duchies.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 3:
            errors.append(f"Line {line_number} must use `Name | Role id | Emoji`.")
            continue

        name, mention, emoji = parts
        if not name:
            errors.append(f"Line {line_number} is missing a name.")
            continue

        mention, mention_error = _normalize_role_mention(mention)
        if mention_error is not None:
            errors.append(f"Line {line_number}: {mention_error}")
            continue

        decoded.append(Duchy(name=name, mention=mention, emoji=emoji))

    return decoded, errors


def _validate(duchies: list[Duchy], guild: discord_utils.Guild | None) -> list[str]:
    if guild is None:
        return ["This command must be used in a server."]

    errors: list[str] = []
    seen_names: set[str] = set()

    if len(duchies) > MAX_DUCHY_OPTIONS:
        errors.append(f"Discord supports at most {MAX_DUCHY_OPTIONS} duchy/city options.")

    for duchy in duchies:
        name_key = duchy.name.casefold()
        if name_key in seen_names:
            errors.append(f"`{duchy.name}` is listed more than once.")
        seen_names.add(name_key)

        if duchy.mention and _role_id(duchy.mention) is not None:
            role_id = _role_id(duchy.mention)
            if role_id is not None and guild.get_role(role_id) is None:
                errors.append(f"`{duchy.name}` uses unknown role {duchy.mention}.")

        if duchy.emoji and not _emoji_exists(duchy.emoji, guild):
            errors.append(f"`{duchy.name}` uses unknown emoji `{duchy.emoji}`.")

    return errors


def _normalize_role_mention(value: str) -> tuple[str, str | None]:
    if not value:
        return "", None

    if value.isdecimal():
        return f"<@&{value}>", None

    if ROLE_MENTION_RE.match(value):
        return value, None

    return value, "role must be empty, a role id, or a role mention."


def _role_id(value: str) -> int | None:
    match = ROLE_MENTION_RE.match(value)
    if match is None:
        return None
    return int(match.group("id"))


def _emoji_exists(emoji: str, guild: discord_utils.Guild) -> bool:
    partial = discord_utils.PartialEmoji.from_str(emoji)

    if partial.id is None:
        return True

    return guild.get_emoji(partial.id) is not None
