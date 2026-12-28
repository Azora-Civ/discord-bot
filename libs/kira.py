"""Reading the messages that the Kira bot relays from the game."""

import re


def plain_name(name: str) -> str:
    """The in-game name as it really is: Kira puts a backslash before underscores, for Discord's formatting."""
    return name.replace("\\", "").strip()


def names_in(content: str, regex: re.Pattern[str]) -> list[str]:
    """The plain name of each match, once each: Kira may put several hits in one message."""
    return list(dict.fromkeys(plain_name(name) for name in regex.findall(content)))
