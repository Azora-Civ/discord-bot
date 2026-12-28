from datetime import UTC, datetime

from citizens.models import Citizen


async def citizen_mention(citizen: str | Citizen | None) -> str:
    if isinstance(citizen, str):
        ign = citizen.strip()
        citizen = await Citizen.find_by_name(ign)
    elif isinstance(citizen, Citizen):
        ign = citizen.in_game_name
    else:
        ign = ""

    if citizen is None:
        return ign

    return discord_mention(citizen.user_id) or ign

def citizen_label(citizen: Citizen, *, with_name: bool = False) -> str:
    """How to show a citizen in an embed: a mention, or the in-game name if no Discord user is linked."""
    name = f"`{citizen.in_game_name}`"
    mention = discord_mention(citizen.user_id)
    if mention is None:
        return name
    return f"{mention} ({name})" if with_name else mention


def discord_mention(user_id: int | None) -> str | None:
    if user_id is None:
        return None
    return f"<@{user_id}>"

def relative_time(value: datetime | int | None) -> str:
    if value is None:
        return "Unknown"
    if isinstance(value, int):
        return f"<t:{value}:R>"
    return f"<t:{int(utc_based(value).timestamp())}:R>"

def time_value(value: datetime) -> str:
    timestamp = int(utc_based(value).timestamp())
    return f"<t:{timestamp}:F>\n<t:{timestamp}:R>"


def utc_based(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def role_mention(role_id: int) -> str:
    return f"<@&{role_id}>"
