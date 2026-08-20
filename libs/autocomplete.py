from discord_utils import app_commands

MAX_CHOICES = 25


def choices(values, current: str) -> list[app_commands.Choice[str]]:
    current = current.casefold()
    unique_values = sorted(set(values), key=lambda value: value.casefold())
    matches = [value for value in unique_values if not current or current in value.casefold()]
    matches.sort(key=lambda value: (not value.casefold().startswith(current), value.casefold()))

    return [
        app_commands.Choice(name=value[:100], value=value[:100])
        for value in matches[:MAX_CHOICES]
    ]
