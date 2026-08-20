import logging
import re
import time

import discord_utils

import config as cfg
from farms.names import clean_name

log = logging.getLogger(__name__)

FARM_EVENT_REGEX = re.compile(r"\*\*\[([^\]]+)\]\*\*.*?\b(started|finished):\s*(.+)", re.IGNORECASE)
KIRA_PLAYER_REGEX = re.compile(r"\*\*\[([^\]]+)\]\*\*")
KIRA_PUBLIC_PING_PLACEHOLDER = "<@!>"
KIRA_PRIVATE_PING_PLACEHOLDER = "<@!p>"


async def handle_kira_message(bot, service, message: discord_utils.Message) -> None:
    if message.author.id != cfg.KIRA_USER_ID:
        return

    await _relay_kira_ping(bot, message)
    event = _farm_event_from_message(message.content)
    if event is None:
        return

    action, farm_name, player_name = event
    now = int(time.time())
    updater = service.update_started_time if action == "started" else service.update_finished_time
    updated = await updater(farm_name, now, last_farmed_by=player_name, source=f"kira_farm_{action}")
    if not updated:
        log.info("Ignored Kira farm event for unknown farm: %s", farm_name)


async def _relay_kira_ping(bot, message: discord_utils.Message) -> None:
    if not _has_kira_ping_placeholder(message.content):
        return

    player_name = _player_name_from_message(message.content)
    citizen = await bot.db.citizens.fetch_by_ign(player_name) if player_name is not None else None
    if not await _delete_kira_ping_message(message):
        return

    if citizen is None or citizen.user_id is None:
        log.info("Deleted Kira ping for unknown or unlinked citizen: %s", player_name or "unknown")
        return

    await _send_relay(bot, message, citizen.user_id)


async def _send_relay(bot, message: discord_utils.Message, user_id: int) -> None:
    relay_content = _replace_kira_ping_placeholder(message.content, user_id)
    allowed_mentions = discord_utils.AllowedMentions(everyone=False, roles=False, users=True)
    try:
        if KIRA_PRIVATE_PING_PLACEHOLDER in message.content:
            user = bot.get_user(user_id) or await bot.fetch_user(user_id)
            await user.send(relay_content, allowed_mentions=allowed_mentions)
            return
        await message.channel.send(relay_content, allowed_mentions=allowed_mentions)
    except discord_utils.HTTPException:
        log.exception("Failed to relay Kira ping for user: %s", user_id)


def _farm_event_from_message(content: str) -> tuple[str, str, str | None] | None:
    if match := FARM_EVENT_REGEX.search(content):
        return match.group(2).lower(), clean_name(match.group(3)), match.group(1).strip()
    return None


def _has_kira_ping_placeholder(content: str) -> bool:
    return KIRA_PUBLIC_PING_PLACEHOLDER in content or KIRA_PRIVATE_PING_PLACEHOLDER in content


def _player_name_from_message(content: str) -> str | None:
    if match := KIRA_PLAYER_REGEX.search(content):
        return match.group(1).strip()
    return None


def _replace_kira_ping_placeholder(content: str, user_id: int) -> str:
    mention = f"<@{user_id}>"
    return content.replace(KIRA_PRIVATE_PING_PLACEHOLDER, mention).replace(KIRA_PUBLIC_PING_PLACEHOLDER, mention)


async def _delete_kira_ping_message(message: discord_utils.Message) -> bool:
    try:
        await message.delete()
    except discord_utils.NotFound:
        return True
    except discord_utils.Forbidden:
        log.exception("Missing permissions to delete Kira ping message: %s", message.id)
        return False
    except discord_utils.HTTPException:
        log.exception("Failed to delete Kira ping message: %s", message.id)
        return False
    return True
