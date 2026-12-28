"""Posts new macros releases, with their GitHub description, in the updates channel."""

import logging
import re

import discord

import config as cfg
import globals
from libs.discord_utils.messages import send_to_updates_channel
from libs.key_value import KeyValue
from macros.mirror import Release, version_key
from macros.settings import UPDATES_CHANNEL

log = logging.getLogger(__name__)

DESCRIPTION_LIMIT = 4096


async def announce_new(releases: list[Release]) -> None:
    """Announce the releases that are newer than the last announced one. `releases` has the newest first."""
    if not releases or not globals.bot.is_ready():
        return

    announced = await KeyValue.get_json(cfg.MACROS_ANNOUNCED_KEY)
    first_time = announced is None  # what is already out then is not news
    announced = announced or {}

    for release in reversed(releases):
        # Apart, because a fix of the finished version can come out after a beta of the next one.
        kind = "beta" if release.prerelease else "release"
        last = announced.get(kind)
        if last is not None and version_key(release.version) <= version_key(last):
            continue
        # Saved before sending, and without a channel too: a broken channel must not warn on every check, and
        # setting one later must not post old releases.
        announced[kind] = release.version
        await KeyValue.set_json(cfg.MACROS_ANNOUNCED_KEY, announced)
        if not first_time and UPDATES_CHANNEL.value is not None:
            await _announce(release)


async def _announce(release: Release) -> None:
    try:
        await send_to_updates_channel(
            UPDATES_CHANNEL.value, embed=release_embed(release), allowed_mentions=discord.AllowedMentions.none()
        )
    except discord.HTTPException:
        log.warning("Could not announce macros %s", release.version, exc_info=True)


def release_embed(release: Release) -> discord.Embed:
    description = readable_notes(release.notes) or "No description."
    if len(description) > DESCRIPTION_LIMIT:
        description = description[: DESCRIPTION_LIMIT - 1] + "…"
    embed = discord.Embed(
        title=f"Macros {release.version}",
        description=description,
        colour=discord.Colour.orange() if release.prerelease else discord.Colour.green(),
    )
    if release.prerelease:
        embed.set_footer(text="Beta: only for those who set their version to beta.")
    return embed


def readable_notes(notes: str) -> str:
    """The release notes semantic-release writes, without the version heading and the links into the private repo."""
    notes = notes.replace("\r\n", "\n").strip()
    notes = re.sub(r"\A#+ \[?v?\d+\.\d+\.\d+.*\n*", "", notes)
    notes = re.sub(r" \(\[[0-9a-f]{7,40}\]\([^)\s]*\)\)", "", notes)  # commits
    notes = re.sub(r"\[([^\]\n]+)\]\(https://github\.com/[^)\s]*\)", r"\1", notes)
    notes = re.sub(r"^(#+ .*)\n+", r"\1\n", notes, flags=re.MULTILINE)
    return re.sub(r"\n{3,}", "\n\n", notes).strip()
