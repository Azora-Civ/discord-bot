import logging

import discord_utils

import config as cfg
from citizens.models import Citizenship
from libs.discord_utils import get_message
from libs.exceptions import BadStateException
from registration.models import Registration, RegistrationStatus
from registration.ui.panels.application import registration_panel
from registration.ui.views.recruiter import registration_recruiter_panel

log = logging.getLogger(__name__)

STATUS_TAG_KEYS = {
    RegistrationStatus.ACCEPTED: cfg.REGISTRATION_ACCEPTED_TAG_ID,
    RegistrationStatus.PENDING: cfg.REGISTRATION_PENDING_TAG_ID,
    RegistrationStatus.REJECTED: cfg.REGISTRATION_REJECTED_TAG_ID,
}
CITIZENSHIP_TAG_KEYS = {
    Citizenship.PRIMARY_CITIZEN: cfg.REGISTRATION_PRIMARY_TAG_ID,
    Citizenship.SECONDARY_CITIZEN: cfg.REGISTRATION_SECONDARY_TAG_ID,
    Citizenship.RESIDENT: cfg.REGISTRATION_RESIDENCY_TAG_ID,
}


async def refresh_active_registration_posts(cog) -> None:
    registrations = await cog.bot.db.registrations.fetch_all()
    if not registrations:
        return

    log.info("Refreshing %d active registration post(s)", len(registrations))
    for registration in registrations:
        try:
            await update_registration_message(cog, registration)
        except Exception:
            log.exception("Failed to refresh registration post: %s", registration.id)


async def update_registration_message(cog, registration: Registration) -> None:
    channel = await _registration_forum(cog.bot)
    msg = await registration_panel(cog.bot, cog.bot.db, registration)
    tags = _registration_tags(channel, registration)

    if not registration.data.thread_id or not registration.data.message_id:
        await _create_registration_thread(cog, channel, msg, tags, registration)
        return

    message = await get_message(cog.bot, registration.data.thread_id, registration.data.message_id)
    if message is None:
        return

    await message.edit(**msg)
    await update_recruiter_message(cog, registration)
    if tags and isinstance(message.channel, discord_utils.Thread):
        await message.channel.edit(applied_tags=tags)


async def update_recruiter_message(cog, registration: Registration) -> None:
    if registration.data.thread_id is None:
        return

    message = await _existing_recruiter_message(cog, registration)
    msg = await registration_recruiter_panel(cog.bot.db, registration)
    if message is not None:
        await message.edit(**msg)
        return

    channel = cog.bot.get_channel(registration.data.thread_id) or await cog.bot.fetch_channel(
        registration.data.thread_id
    )
    if isinstance(channel, discord_utils.Thread):
        recruiter_message = await channel.send(**msg)
        registration.data.recruiter_message_id = recruiter_message.id
        if registration.status == RegistrationStatus.PENDING:
            await cog.service.save_registration(registration, dispatch_events=False)


async def _registration_forum(bot) -> discord_utils.ForumChannel:
    if cfg.REGISTRATION_FORUM_ID is None:
        raise BadStateException("Registration forum is not configured.")

    channel = bot.get_channel(cfg.REGISTRATION_FORUM_ID) or await bot.fetch_channel(cfg.REGISTRATION_FORUM_ID)
    if not isinstance(channel, discord_utils.ForumChannel):
        raise BadStateException("Configured registration channel is not a forum channel.")
    return channel


async def _create_registration_thread(cog, channel, msg, tags, registration) -> None:
    thread_msg = dict(msg)
    if tags:
        thread_msg["applied_tags"] = tags

    thread_with_message = await channel.create_thread(**thread_msg)
    registration.data.thread_id = thread_with_message.thread.id
    registration.data.message_id = thread_with_message.message.id
    recruiter_message = await thread_with_message.thread.send(
        **await registration_recruiter_panel(cog.bot.db, registration)
    )
    registration.data.recruiter_message_id = recruiter_message.id

    if registration.status == RegistrationStatus.PENDING:
        await cog.service.save_registration(registration, dispatch_events=False)


async def _existing_recruiter_message(cog, registration: Registration):
    if registration.data.recruiter_message_id is None:
        return None
    return await get_message(cog.bot, registration.data.thread_id, registration.data.recruiter_message_id)


def _registration_tags(channel: discord_utils.ForumChannel, registration: Registration) -> list[discord_utils.ForumTag]:
    tag_ids = [
        STATUS_TAG_KEYS[registration.status],
        CITIZENSHIP_TAG_KEYS[registration.citizenship_type],
    ]
    return [tag for tag_id in tag_ids if tag_id is not None for tag in [_forum_tag_by_id(channel, tag_id)] if tag]


def _forum_tag_by_id(channel: discord_utils.ForumChannel, tag_id: int) -> discord_utils.ForumTag | None:
    return next((tag for tag in channel.available_tags if tag.id == tag_id), None)
