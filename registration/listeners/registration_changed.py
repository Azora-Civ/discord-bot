import discord
from tortoise.signals import post_save

import config as cfg
import globals
from citizens.models import Citizenship
from libs.discord_utils.messages import get_message
from libs.exceptions import BadStateException
from registration.models import Registration, RegistrationStatus
from registration.ui.citizen_application_panel import registration_panel
from registration.ui.recruiter_select_panel import registration_recruiter_panel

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

@post_save(Registration)
async def _update_panel_on_change(sender, instance, *args, **kwargs):
    await update_registration_message(instance)
    if instance.status == RegistrationStatus.REJECTED or instance.status == RegistrationStatus.ACCEPTED:
        await instance.delete()

async def update_registration_message(registration: Registration) -> None:
    channel = await _get_channel()
    msg = await registration_panel(registration)
    tags = _get_tags(channel, registration)

    if not registration.thread_id or not registration.message_id:
        await _create_registration_thread(channel, msg, tags, registration)
        return

    message = await get_message(registration.thread_id, registration.message_id)
    if message is None:
        return

    await message.edit(**msg)
    await update_recruiter_message(registration)
    if tags and isinstance(message.channel, discord.Thread):
        await message.channel.edit(applied_tags=tags)


async def update_recruiter_message(registration: Registration) -> None:
    if registration.data.get("thread_id") is None:
        return

    message = await _existing_recruiter_message(registration)
    msg = await registration_recruiter_panel(registration)
    if message is not None:
        await message.edit(**msg)
        return

    thread_id = registration.thread_id
    bot = globals.bot
    channel = bot.get_channel(thread_id) or await bot.fetch_channel(thread_id)
    if isinstance(channel, discord.Thread):
        recruiter_message = await channel.send(**msg)
        registration.data["recruiter_message_id"] = recruiter_message.id
        if registration.status == RegistrationStatus.PENDING:
            await registration.save(update_fields=["data"])


async def _get_channel() -> discord.ForumChannel:
    if cfg.REGISTRATION_FORUM_ID is None:
        raise BadStateException("Registration forum is not configured.")

    bot = globals.bot

    channel = bot.get_channel(cfg.REGISTRATION_FORUM_ID) or await bot.fetch_channel(cfg.REGISTRATION_FORUM_ID)
    if not isinstance(channel, discord.ForumChannel):
        raise BadStateException("Configured registration channel is not a forum channel.")
    return channel


async def _create_registration_thread(channel, msg, tags, registration) -> None:
    thread_msg = dict(msg)
    if tags:
        thread_msg["applied_tags"] = tags

    thread_with_message = await channel.create_thread(**thread_msg)
    registration.thread_id = thread_with_message.thread.id
    registration.message_id = thread_with_message.message.id
    recruiter_message = await thread_with_message.thread.send(
        **await registration_recruiter_panel(registration)
    )
    registration.recruiter_message_id = recruiter_message.id

    if registration.status == RegistrationStatus.PENDING:
        await registration.save(update_fields=["data"])


async def _existing_recruiter_message(registration: Registration):
    if registration.recruiter_message_id is None:
        return None
    return await get_message(registration.thread_id, registration.recruiter_message_id)


def _get_tags(channel: discord.ForumChannel, registration: Registration) -> list[discord.ForumTag]:
    tag_ids = [
        STATUS_TAG_KEYS[registration.status],
        CITIZENSHIP_TAG_KEYS[registration.citizenship_type],
    ]
    return [
        tag
        for tag_id in tag_ids if tag_id is not None
        for tag in [_forum_tag_by_id(channel, tag_id)] if tag
    ]


def _forum_tag_by_id(channel: discord.ForumChannel, tag_id: int) -> discord.ForumTag | None:
    return next((tag for tag in channel.available_tags if tag.id == tag_id), None)
