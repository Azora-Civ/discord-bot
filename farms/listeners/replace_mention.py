import re

import discord
from discord import User

from citizens.models import Citizen
from libs.discord_utils.users import get_user, is_kira
from libs.kira import plain_name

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

    content = message.content
    player = await _user_from_message(content)
    if not player:
        return

    content = _replace_mention(content, player)

    target = player if PRIVATE_PING_PLACEHOLDER in message.content else message.channel

    await target.send(content)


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

async def _user_from_message(content: str) -> User | None:
    match = KIRA_PLAYER_REGEX.search(content)
    if not match:
        return None

    player_name = plain_name(match.group(1))
    citizen = await Citizen.filter(in_game_name__iexact=player_name).first()
    if not citizen:
        return None
    if not citizen.user_id:
        return None

    return await get_user(citizen.user_id)
