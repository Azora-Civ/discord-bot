"""/config buttons for registration setup that aren't plain values."""

import discord

from libs import settings
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from registration.leaderboard import RECRUITING_LEADERBOARD
from registration.settings import SECTION
from registration.ui.edit_registration_embed_modal import RegistrationEmbedModal
from registration.ui.registrator_panel import get_embed_config, registration_panel
from registration.ui.set_duchy_modal import set_duchy_modal


async def _edit_duchies(interaction: discord.Interaction) -> None:
    await interaction.response.send_modal(await set_duchy_modal())


async def _edit_panel_embed(interaction: discord.Interaction) -> None:
    await interaction.response.send_modal(RegistrationEmbedModal(await get_embed_config()))


async def _post_panel(interaction: discord.Interaction) -> None:
    if not isinstance(interaction.channel, discord.abc.Messageable):
        raise BadRequestException("Use /config in the channel where the panel should go.")
    await interaction.channel.send(**await registration_panel())
    await respond(interaction, content="Registration panel posted in this channel.")


def register() -> None:
    settings.register_action(settings.Action(SECTION, "Duchies", _edit_duchies, emoji="🏰"))
    settings.register_action(settings.Action(SECTION, "Panel text", _edit_panel_embed, emoji="📝"))
    settings.register_action(
        settings.Action(SECTION, "Post panel here", _post_panel, emoji="📌", style=discord.ButtonStyle.success)
    )
    settings.register_action(
        settings.Action(
            SECTION,
            "Post live leaderboard here",
            RECRUITING_LEADERBOARD.post_live_here,
            emoji="🏆",
            style=discord.ButtonStyle.success,
        )
    )
