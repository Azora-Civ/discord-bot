import discord
from discord import app_commands

from libs.discord_utils.messages import respond
from libs.interactions import try_accept
from taskboards.actions import mark_tasks
from taskboards.autocomplete import task_autocomplete, task_from_option
from taskboards.models import TaskState


@app_commands.describe(task="The task that is done.")
@app_commands.autocomplete(task=task_autocomplete)
async def mark_task(interaction: discord.Interaction, task: str) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        target = await task_from_option(interaction, task)
        await mark_tasks(target.board, [target], TaskState.DONE, interaction.user)
        await respond(interaction, content=f"Marked **{target.name}** done on **{target.board.title}**.")
