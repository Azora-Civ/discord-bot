from typing import Any

import discord
from discord import Message

import globals


async def get_channel(channel_id: int):
    bot = globals.bot
    try:
        return bot.get_channel(channel_id) or await bot.fetch_channel(channel_id)
    except discord.NotFound:
        return None


async def get_message(channel_id: int, message_id: int) -> Message | None:
    channel = await get_channel(channel_id)
    if channel is None:
        return None
    try:
        return await channel.fetch_message(message_id)
    except discord.NotFound:
        return None


async def respond(
    interaction: discord.Interaction,
    ephemeral: bool = True,
    edit_original: bool = True,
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


