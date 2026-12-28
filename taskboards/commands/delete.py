import discord
from discord import app_commands

from libs.discord_utils.messages import get_message, respond
from libs.interactions import try_accept
from libs.log_channel import REMOVAL, report
from taskboards.autocomplete import board_autocomplete, board_from_option
from taskboards.refresh import forget
from taskboards.ui.configure_modal import require_admin


@app_commands.describe(board="The board to delete, with all its tasks.")
@app_commands.autocomplete(board=board_autocomplete)
async def delete_board(interaction: discord.Interaction, board: str) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return
        require_admin(interaction)

        target = await board_from_option(board)
        if target.message_id is not None:
            message = await get_message(target.channel_id, target.message_id)
            if message is not None:
                await message.delete()

        await target.delete()
        forget(target.id)
        report(f"Task board deleted: {target.title}", colour=REMOVAL, actor=interaction.user)
        await respond(interaction, content=f"Board **{target.display_name}** deleted.")
