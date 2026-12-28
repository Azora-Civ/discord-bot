"""Reading the messages that the Kira bot relays from the game."""


def plain_name(name: str) -> str:
    """The in-game name as it really is: Kira puts a backslash before underscores, for Discord's formatting."""
    return name.replace("\\", "").strip()
