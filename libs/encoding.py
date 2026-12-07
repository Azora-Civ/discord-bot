import base64
import zlib

from libs.exceptions import BadRequestException


def deflate_text(text: str) -> str:
    compressed = zlib.compress(text.encode("utf-8"), level=9)
    return base64.b64encode(compressed).decode("ascii")


def inflate_text(encoded: str) -> str:
    compressed = base64.b64decode(encoded)
    return zlib.decompress(compressed).decode("utf-8")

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

def format_interval(seconds: int) -> str:
    hours, remainder = divmod(seconds, 60 * 60)
    minutes = remainder // 60
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    return " ".join(parts) or "0m"
