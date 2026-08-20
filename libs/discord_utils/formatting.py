from datetime import datetime, UTC

from citizens.models import Citizen


def user_mention(citizen: Citizen) -> str:
    if citizen.user_id is None:
        return "Unlinked"
    return f"<@{citizen.user_id}>"

def relative_time(value: datetime) -> str:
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
