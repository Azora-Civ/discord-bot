"""Runtime settings, edited through /config and stored in the key_values table.

Features declare their settings with `Setting(...)`; declaring one registers it. Values are loaded into
memory once at startup (`load()`), so reading `setting.value` is synchronous and cheap. Settings that used
to come from environment variables name them in `env`: the first start copies the env value into the
database, after which the database is the only source.
"""

import json
import logging
import os
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from enum import Enum
from typing import Any

import discord

from libs.key_value import KeyValue

log = logging.getLogger(__name__)


class Kind(Enum):
    ROLE = "role"
    ROLE_LIST = "role_list"
    USER = "user"
    TEXT_CHANNEL = "text_channel"
    FORUM = "forum"
    FORUM_TAG = "forum_tag"
    TEXT = "text"
    INT = "int"
    INT_LIST = "int_list"
    BOOL = "bool"


SELECT_KINDS = {Kind.ROLE, Kind.ROLE_LIST, Kind.USER, Kind.TEXT_CHANNEL, Kind.FORUM, Kind.FORUM_TAG}
MODAL_KINDS = {Kind.TEXT, Kind.INT, Kind.INT_LIST}

_REGISTRY: dict[str, "Setting"] = {}
_values: dict[str, Any] = {}
_section_order: list[str] = []


@dataclass(eq=False)
class Setting:
    key: str
    section: str
    label: str
    kind: Kind
    description: str = ""
    default: Any = None
    env: tuple[str, ...] = ()  # legacy env vars, first one set wins; copied into the database once
    minimum: int | None = None
    forum: "Setting | None" = None  # FORUM_TAG only: the forum whose tags are offered
    allow_threads: bool = False  # TEXT_CHANNEL only: threads can be picked too
    normalize: Callable[[Any], Any] | None = None
    on_change: Callable[[], None] | None = None  # called after a new value is saved

    def __post_init__(self) -> None:
        if self.key in _REGISTRY:
            raise ValueError(f"Setting {self.key} declared twice")
        _REGISTRY[self.key] = self

    @property
    def value(self) -> Any:
        return _values.get(self.key, self.default)

    @property
    def optional(self) -> bool:
        return self.default is None


@dataclass(eq=False)
class Action:
    """A button in a /config section that does something rather than store a value."""

    section: str
    label: str
    callback: Callable[[discord.Interaction], Awaitable[None]]
    emoji: str | None = None
    style: discord.ButtonStyle = discord.ButtonStyle.secondary


_ACTIONS: list[Action] = []


def register_action(action: Action) -> None:
    _ACTIONS.append(action)


def sections() -> list[str]:
    """Section names: those given to load() first, then any others in declaration order."""
    declared = dict.fromkeys(setting.section for setting in _REGISTRY.values())
    return [name for name in _section_order if name in declared] + [
        name for name in declared if name not in _section_order
    ]


def settings_in(section: str) -> list[Setting]:
    return [setting for setting in _REGISTRY.values() if setting.section == section]


def actions_in(section: str) -> list[Action]:
    return [action for action in _ACTIONS if action.section == section]


async def load(section_order: Iterable[str] = ()) -> None:
    """Read every registered setting, seeding it from its legacy env var the first time."""
    if section_order:
        _section_order[:] = section_order
    stored = {row.key: row.value for row in await KeyValue.filter(key__in=list(_REGISTRY))}

    for key, setting in _REGISTRY.items():
        if key not in stored:
            env_value = next((os.getenv(name) for name in setting.env if os.getenv(name)), None)
            if env_value is not None:
                try:
                    await set_value(setting, parse(setting, env_value))
                    log.info("Copied setting %s from environment", key)
                except ValueError:
                    log.warning("Ignoring invalid environment value for setting %s", key)
            continue

        try:
            _values[key] = _decode(setting, stored[key])
        except (ValueError, TypeError):
            log.warning("Ignoring unreadable stored value for setting %s", key)


def validate(setting: Setting, value: Any) -> Any:
    """The value as it will be stored. Raises ValueError with a user-facing message."""
    if value is None and not setting.optional:
        raise ValueError(f"{setting.label} cannot be empty.")
    if value is not None and setting.normalize is not None:
        value = setting.normalize(value)
    return value


async def set_value(setting: Setting, value: Any) -> None:
    value = validate(setting, value)
    await KeyValue.set_str(setting.key, _encode(setting, value))
    _values[setting.key] = value
    if setting.on_change is not None:
        setting.on_change()


def parse(setting: Setting, raw: str) -> Any:
    """Turn typed or env text into a value. Raises ValueError with a user-facing message."""
    raw = raw.strip()
    if not raw:
        return None

    if setting.kind == Kind.TEXT:
        return raw

    if setting.kind == Kind.INT_LIST:
        values = _ints(raw.replace(",", " ").split(), setting)
        return tuple(sorted(set(values)))

    return _ints([raw], setting)[0]


def display(setting: Setting) -> str:
    value = setting.value
    if value is None:
        return "*Not set*"

    match setting.kind:
        case Kind.ROLE:
            return f"<@&{value}>"
        case Kind.ROLE_LIST:
            return " ".join(f"<@&{role_id}>" for role_id in value) or "*Not set*"
        case Kind.USER:
            return f"<@{value}>"
        case Kind.TEXT_CHANNEL | Kind.FORUM:
            return f"<#{value}>"
        case Kind.INT_LIST:
            return ", ".join(f"{number:,}" for number in value)
        case Kind.BOOL:
            return "On" if value else "Off"
        case Kind.TEXT:
            return f"`{discord.utils.escape_markdown(value)}`"
        case _:
            return str(value)


def _ints(parts: Iterable[str], setting: Setting) -> list[int]:
    try:
        numbers = [int(part.replace("_", "")) for part in parts]
    except ValueError:
        raise ValueError(f"{setting.label} must be whole numbers.") from None

    if setting.minimum is not None and any(number < setting.minimum for number in numbers):
        raise ValueError(f"{setting.label} must be at least {setting.minimum}.")
    return numbers


# Stored formats match what the old /farms and /registration commands wrote, so their values carry over.
def _encode(setting: Setting, value: Any) -> str:
    if value is None:
        return ""
    if setting.kind in (Kind.INT_LIST, Kind.ROLE_LIST):
        return json.dumps(list(value))
    if setting.kind == Kind.BOOL:
        return str(int(value))
    return str(value)


def _decode(setting: Setting, raw: str) -> Any:
    if raw == "":
        return None
    if setting.kind == Kind.TEXT:
        return raw
    if setting.kind in (Kind.INT_LIST, Kind.ROLE_LIST):
        decoded = json.loads(raw)
        # A ROLE_LIST may reuse the key of a former single ROLE setting, stored as a bare id.
        numbers = decoded if isinstance(decoded, list) else [decoded]
        return tuple(int(number) for number in numbers)
    if setting.kind == Kind.BOOL:
        return bool(int(raw))
    return int(raw)
