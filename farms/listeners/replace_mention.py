import logging
import re

import discord
from discord import User

from citizens.models import Citizen
from libs.discord_utils.users import get_user, is_kira
from libs.kira import plain_name

log = logging.getLogger(__name__)

PUBLIC_PING_PLACEHOLDER = "<@!>"
PRIVATE_PING_PLACEHOLDER = "<@!p>"
KIRA_PLAYER_REGEX = re.compile(r"\*\*\[([^\]]+)\]\*\*") # matches: **[?]**

async def replace_mention(message: discord.Message):
    if not is_kira(message.author):
        return

    content = message.content

    if not _includes_placeholder(content):
        return

    await message.delete(delay=0.1)

    # Kira may put several chat messages in one: each ping is for the player who said that line.
    public, private = [], []
    for line in content.splitlines():
        if not _includes_placeholder(line):
            public.append(line)
            continue
        player = await _user_from_line(line)
        if not player:
            continue
        text = _replace_mention(line, player)
        if PRIVATE_PING_PLACEHOLDER in line:
            private.append((player, text))
        else:
            public.append(text)

    if public:
        await message.channel.send("\n".join(public))
    for player, text in private:
        try:
            await player.send(text)
        except discord.HTTPException:  # one closed DM must not stop the rest
            log.exception("Failed to send a private ping to %s", player.id)


def _includes_placeholder(content: str):
    if PUBLIC_PING_PLACEHOLDER in content:
        return True
    if PRIVATE_PING_PLACEHOLDER in content:
        return True
    return False

def _replace_mention(content: str, player: User):
    mention = player.mention
    for placeholder in [PUBLIC_PING_PLACEHOLDER, PRIVATE_PING_PLACEHOLDER]:
        content = content.replace(placeholder, mention)
    return content

async def _user_from_line(line: str) -> User | None:
    match = KIRA_PLAYER_REGEX.search(line)
    if not match:
        return None

    citizen = await Citizen.find_by_name(plain_name(match.group(1)))
    if not citizen:
        return None
    if not citizen.user_id:
        return None

    return await get_user(citizen.user_id)
