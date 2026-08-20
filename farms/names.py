import re

from libs.exceptions import BadRequestException

FARM_LAYER_REGEX = re.compile(r"^(?P<base>.+?)\s+L(?P<layer>\d+)$", re.IGNORECASE)


def clean_name(name: str) -> str:
    cleaned = name.strip().strip("`")
    if not cleaned:
        raise BadRequestException("Farm name cannot be empty.")
    return cleaned


def farm_layer(name: str) -> tuple[str, int | None]:
    if match := FARM_LAYER_REGEX.match(name.strip()):
        return match.group("base").strip(), int(match.group("layer"))

    return name, None


def layer_name(base_name: str, layer: int) -> str:
    return f"{base_name} L{layer}"


def set_optional_text(data: dict[str, object], key: str, value: str | None) -> None:
    if value is None:
        return

    cleaned = value.strip()
    if cleaned:
        data[key] = cleaned
    else:
        data.pop(key, None)


def parse_interval(value: str) -> int:
    total_seconds = 0
    parts = value.lower().split()
    if not parts:
        raise BadRequestException("Time intervals cannot be empty.")

    for part in parts:
        total_seconds += _parse_interval_part(part)

    return total_seconds


def _parse_interval_part(part: str) -> int:
    unit = part[-1]
    amount = part[:-1]
    if unit not in {"h", "m"} or not amount:
        raise BadRequestException(f"Invalid time interval part: `{part}`.")

    try:
        parsed_amount = int(amount)
    except ValueError as exc:
        raise BadRequestException(f"Invalid time interval amount: `{part}`.") from exc

    if parsed_amount <= 0:
        raise BadRequestException(f"Time interval amounts must be positive: `{part}`.")

    return parsed_amount * 60 * 60 if unit == "h" else parsed_amount * 60
