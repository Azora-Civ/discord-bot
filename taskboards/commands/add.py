import discord
from discord import app_commands

from libs.discord_utils.messages import respond
from libs.interactions import try_accept
from taskboards.actions import add_task
from taskboards.autocomplete import managed_board_autocomplete, managed_board_from_option
from taskboards.helpers import one_off_spec


@app_commands.describe(
    task="What has to be done.",
    wait="When it becomes due, e.g. 3d or 12h30m. Default: now.",
    delete_time="How long it stays on the board once done, e.g. 1d or 0. Default: 1d.",
    board="Only needed when there are several boards here.",
)
@app_commands.autocomplete(board=managed_board_autocomplete)
async def add_one_off(
    interaction: discord.Interaction, task: str, wait: str = "now", delete_time: str = "1d", board: str | None = None
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        target = await managed_board_from_option(interaction, board)
        spec = one_off_spec(task, wait, delete_time)
        await add_task(target, spec, interaction.user)
        await respond(interaction, content=f"Added **{spec.name}** to **{target.title}**: {spec.summary}.")
