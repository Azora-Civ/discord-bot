import base64
import re
import zlib

from libs.exceptions import BadRequestException


def deflate_text(text: str) -> str:
    compressed = zlib.compress(text.encode("utf-8"), level=9)
    return base64.b64encode(compressed).decode("ascii")


def inflate_text(encoded: str) -> str:
    compressed = base64.b64decode(encoded)
    return zlib.decompress(compressed).decode("utf-8")

UNIT_SECONDS = {"w": 7 * 24 * 60 * 60, "d": 24 * 60 * 60, "h": 60 * 60, "m": 60}
INTERVAL_UNITS = ("h", "m")
DURATION_UNITS = ("w", "d", "h", "m")
_PART_RE = re.compile(r"(\d*)([a-z]?)")


def parse_interval(value: str) -> int:
    """Hours and minutes, e.g. `12h 35m`."""
    return _parse(value, INTERVAL_UNITS)


def parse_duration(value: str) -> int:
    """Weeks, days, hours and minutes, e.g. `7d`, `1w 2d` or `12h30m`."""
    return _parse(value, DURATION_UNITS)


def _parse(value: str, units: tuple[str, ...]) -> int:
    total_seconds = 0
    parts = value.lower().split()
    if not parts:
        raise BadRequestException("Time intervals cannot be empty.")

    for part in parts:
        total_seconds += _parse_interval_part(part, units)

    return total_seconds


def _parse_interval_part(part: str, units: tuple[str, ...]) -> int:
    # A part may chain several amounts, e.g. `12h30m`.
    pieces = [match for match in _PART_RE.finditer(part) if match.group(0)]
    if not pieces or "".join(match.group(0) for match in pieces) != part:
        raise BadRequestException(f"Invalid time interval part: `{part}`.")

    total = 0
    for match in pieces:
        amount, unit = match.groups()
        if unit not in units or not amount:
            raise BadRequestException(f"Invalid time interval part: `{part}`. Use {', '.join(units)}.")
        parsed_amount = int(amount)
        if parsed_amount <= 0:
            raise BadRequestException(f"Time interval amounts must be positive: `{part}`.")
        total += parsed_amount * UNIT_SECONDS[unit]
    return total


def format_interval(seconds: int) -> str:
    """Hours and minutes, e.g. `36h 5m`."""
    return _format(seconds, INTERVAL_UNITS)


def format_duration(seconds: int) -> str:
    """Largest units first, e.g. `1w 2d 3h`."""
    return _format(seconds, DURATION_UNITS)


def _format(seconds: int, units: tuple[str, ...]) -> str:
    parts = []
    remainder = seconds
    for unit in units:
        amount, remainder = divmod(remainder, UNIT_SECONDS[unit])
        if amount:
            parts.append(f"{amount}{unit}")
    return " ".join(parts) or f"0{units[-1]}"
