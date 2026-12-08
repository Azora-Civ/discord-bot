"""/config buttons for farm setup that aren't plain values."""

import discord

import config as cfg
from farms.listeners.live_leaderboard import live_leaderboard_panel
from farms.settings import SECTION
from farms.ui.all_farms_panel import all_farms_panel
from libs import settings
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.key_value import KeyValue


async def _post_panel(interaction: discord.Interaction) -> None:
    if not isinstance(interaction.channel, discord.abc.Messageable):
        raise BadRequestException("Use /config in the channel where the panel should go.")

    message = await interaction.channel.send(**await all_farms_panel())
    await KeyValue.set_int(cfg.FARMS_PANEL_CHANNEL_ID_KEY, message.channel.id)
    await KeyValue.set_int(cfg.FARMS_PANEL_MESSAGE_ID_KEY, message.id)
    await respond(interaction, content="Live farms panel posted in this channel; it replaces any older one.")


async def _post_live_leaderboard(interaction: discord.Interaction) -> None:
    if not isinstance(interaction.channel, discord.abc.Messageable):
        raise BadRequestException("Use /config in the channel where the leaderboard should go.")

    message = await interaction.channel.send(**await live_leaderboard_panel())
    await KeyValue.set_int(cfg.FARMS_LIVE_LEADERBOARD_CHANNEL_ID_KEY, message.channel.id)
    await KeyValue.set_int(cfg.FARMS_LIVE_LEADERBOARD_MESSAGE_ID_KEY, message.id)
    await respond(interaction, content="Live monthly leaderboard posted in this channel; it replaces any older one.")


def register() -> None:
    settings.register_action(
        settings.Action(SECTION, "Post farms panel here", _post_panel, emoji="📌", style=discord.ButtonStyle.success)
    )
    settings.register_action(
        settings.Action(
            SECTION,
            "Post live leaderboard here",
            _post_live_leaderboard,
            emoji="🏆",
            style=discord.ButtonStyle.success,
        )
    )
