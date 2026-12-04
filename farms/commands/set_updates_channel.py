import discord
from discord import app_commands

import config as cfg
from farms.listeners.monthly_leaderboard import month_key
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.key_value import KeyValue


@app_commands.default_permissions(administrator=True)
@app_commands.checks.has_permissions(administrator=True)
@app_commands.describe(channel="Channel for farm updates. Defaults to this channel.")
async def set_updates_channel(
    interaction: discord.Interaction,
    *,
    channel: discord.TextChannel | None = None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        channel = channel or interaction.channel
        if not isinstance(channel, discord.abc.Messageable) or isinstance(channel, discord.ForumChannel):
            raise BadRequestException("Farm updates need a text channel.")

        await KeyValue.set_int(cfg.FARMS_UPDATES_CHANNEL_ID_KEY, channel.id)
        # Start the monthly cycle from now, so the first leaderboard covers this month rather than history.
        if await KeyValue.get_str(cfg.FARMS_LEADERBOARD_LAST_MONTH_KEY) is None:
            await KeyValue.set_str(cfg.FARMS_LEADERBOARD_LAST_MONTH_KEY, month_key())

        await respond(
            interaction,
            content=(
                f"Farm updates will be posted in {channel.mention}: "
                "a leaderboard at the start of each month and farming milestones."
            ),
        )
