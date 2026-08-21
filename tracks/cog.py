from typing import TYPE_CHECKING

from discord import app_commands
from discord.ext import commands

import config as cfg
import globals
from tracks.commands.list import list_tracks
from tracks.commands.set import set_track
from tracks.commands.rerank import promote, demote

if TYPE_CHECKING:
    from main import RoyalSteward


class TracksCog(commands.Cog):
    def __init__(self, bot: "RoyalSteward"):
        self.bot = bot
        self.service = bot.services.tracks

    root_group = app_commands.Group(
        name="track",
        description="Commands for managing ordered role tracks.",
    )

    set = root_group.command(
        name="set",
        description="[ADMIN] Set the ordered roles in a track.",
    )(set_track)

    list = root_group.command(
        name="list",
        description="[ADMIN] List configured role tracks.",
    )(list_tracks)

    promote = root_group.command(
        name="promote",
        description="[ADMIN] Move a user to the next role in a track.",
    )(promote)

    demote = root_group.command(
        name="demote",
        description="[ADMIN] Move a user to the previous role in a track.",
    )(demote)


async def setup(bot: "RoyalSteward"):
    await bot.add_cog(TracksCog(bot), guild=globals.guild)
