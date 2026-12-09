import logging
from typing import Any

import discord
from discord import Message

import globals

log = logging.getLogger(__name__)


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


async def send_to_updates_channel(channel_id: int | None, **message: Any) -> bool:
    """Send to a configured updates channel (a text channel or thread). Returns False if none is usable."""
    if channel_id is None:
        return False

    channel = await get_channel(channel_id)
    if not isinstance(channel, discord.abc.Messageable) or isinstance(channel, discord.ForumChannel):
        log.warning("Updates channel %s is missing or not a text channel or thread", channel_id)
        return False

    # Sending into an archived, unlocked thread reopens it, so an archived thread keeps working.
    await channel.send(**message)
    return True
