import discord
from discord import app_commands

from libs.autocomplete import MAX_CHOICES
from libs.exceptions import BadRequestException
from taskboards.models import TaskBoard


async def board_autocomplete(interaction: discord.Interaction, current: str) -> list[app_commands.Choice[str]]:
    current = current.casefold().lstrip("#")
    boards = [
        board
        for board in await TaskBoard.all()
        if not current or current in board.title.casefold() or current == str(board.id)
    ]
    return [app_commands.Choice(name=board.display_name[:100], value=str(board.id)) for board in boards][:MAX_CHOICES]


async def board_from_option(value: str) -> TaskBoard:
    """The board an autocompleted option names: its id, `#id`, or its exact title."""
    value = value.strip()
    board = None
    if value.lstrip("#").isdigit():
        board = await TaskBoard.get_or_none(id=int(value.lstrip("#")))
    if board is None:
        board = await TaskBoard.filter(title__iexact=value).first()
    if board is None:
        raise BadRequestException(f"No task board `{value}`. Pick one from the list.")
    return board
