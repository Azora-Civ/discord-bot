from typing import Any

import discord
from discord import Message
from discord.ext.commands import Bot


async def get_message(client: Bot, channel_id: int, message_id: int) -> Message | None:
    try:
        channel = client.get_channel(channel_id) or await client.fetch_channel(channel_id)
        message = await channel.fetch_message(message_id)
        return message
    except discord.NotFound:
        return None

async def respond(
    interaction: discord.Interaction,
    *,
    edit_original: bool = False,
    ephemeral: bool,
    **message: Any,
) -> None:
    """
    Send a message to the user. Either sends a response, edits original, or sends a followup.
    :param interaction:
    :param edit_original:
    :param ephemeral:
    :param message:
    :return:
    """
    if not interaction.response.is_done():
        await interaction.response.send_message(
            ephemeral=ephemeral,
            **message,
        )
    elif edit_original:
        await interaction.edit_original_response(**message)
    else:
        await interaction.followup.send(
            ephemeral=ephemeral,
            **message,
        )

async def respond_if_empty(
    interaction: discord.Interaction,
    **msg: Any,
) -> None:
    try:
        message = await interaction.original_response()
    except discord.NotFound:
        return

    if not any(
        (
            message.content,
            message.embeds,
            message.attachments,
            message.components,
        )
    ):
        await interaction.edit_original_response(**msg)


