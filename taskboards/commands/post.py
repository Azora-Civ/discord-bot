import discord
from discord import app_commands

from libs.discord_utils.messages import get_message, respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.log_channel import report
from taskboards.autocomplete import board_autocomplete, board_from_option
from taskboards.models import TaskBoard
from taskboards.refresh import forget
from taskboards.ui.board_panel import board_message

DEFAULT_TITLE = "📋 Task board"


@app_commands.describe(
    board="Move an existing board here. Leave empty to create a new board.",
    title="Title of a new board. You can change it later under Manage → Configure.",
)
@app_commands.autocomplete(board=board_autocomplete)
async def post_board(interaction: discord.Interaction, board: str | None = None, title: str | None = None) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        channel = interaction.channel
        if not isinstance(channel, discord.abc.Messageable) or isinstance(channel, discord.ForumChannel):
            raise BadRequestException("Use this in the channel or thread where the board should go.")

        if board is None:
            existing = None
            target = TaskBoard(title=(title or DEFAULT_TITLE).strip()[:256], channel_id=channel.id)
            await target.save()  # needs an id for its Manage button
        else:
            existing = await board_from_option(board)
            target = existing
            if title:
                raise BadRequestException("To rename an existing board, use ⚙️ Manage → Configure on it.")

        old_location = (target.channel_id, target.message_id)
        message = await channel.send(**await board_message(target))
        target.channel_id, target.message_id = message.channel.id, message.id
        await target.save()
        forget(target.id)

        if existing is not None and old_location[1] is not None:
            old = await get_message(*old_location)
            if old is not None:
                await old.delete()

        if existing is None:
            report(f"Task board created: {target.title}", f"In {message.jump_url}", actor=interaction.user)
            text = (
                f"Board **{target.display_name}** posted. Click **⚙️ Manage → Configure** on it to add tasks, "
                "choose who can manage it and set up due alerts."
            )
        else:
            report(f"Task board moved: {target.title}", f"To {message.jump_url}", actor=interaction.user)
            text = f"Board **{target.display_name}** moved here."
        await respond(interaction, content=text)
