import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import discord

from libs.discord_utils.messages import respond as _respond
from libs.discord_utils.messages import respond_if_empty
from libs.exceptions import ShownException
from libs.logger import get_caller_logger


@asynccontextmanager
async def try_accept(
    interaction: discord.Interaction,
    *,
    defer: bool = True,
    ephemeral: bool = True,
    logger: logging.Logger | None = None,
) -> AsyncIterator[bool]:
    """
    Checks whether the bot is responding to an interaction.
    Also manages the lifecycle of the interaction.
    And ensures at least a response is made.
    """

    bot = interaction.client
    logger = logger or get_caller_logger(depth=2)

    if not hasattr(bot, "interaction_lease"):
        raise RuntimeError("Interaction client does not support interaction leases.")

    with bot.interaction_lease() as accepted:
        if not accepted:
            await _respond(
                interaction,
                ephemeral=ephemeral,
                content="The bot is shutting down. Try again in a moment.",
            )
            yield False
            return

        deferred = False

        try:
            if defer:
                await interaction.response.defer(
                    thinking=True,
                    ephemeral=ephemeral,
                )
                deferred = True

            yield True

        except ShownException as error:
            logger.info("Interaction returned user-facing error: %s", error)
            await _respond(
                interaction,
                edit_original=deferred,
                ephemeral=ephemeral,
                **error.data,
            )

        except Exception:
            logger.exception("Interaction failed: %s by %s", _describe(interaction), interaction.user.mention)
            await _respond(
                interaction,
                edit_original=deferred,
                ephemeral=ephemeral,
                content="Unexpected error.",
            )
            raise

        else:
            if deferred:
                await respond_if_empty(interaction, content="Done.")


def _describe(interaction: discord.Interaction) -> str:
    """Name what was used, for error logs: /command, or the button/select/modal's custom id."""
    if interaction.command is not None:
        return f"`/{interaction.command.qualified_name}`"
    custom_id = (interaction.data or {}).get("custom_id")
    return f"{interaction.type.name} `{custom_id}`" if custom_id else interaction.type.name
