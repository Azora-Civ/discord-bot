import discord
from tortoise.signals import post_save

from citizens.models import Citizenship
from libs.discord_utils.messages import get_channel, get_message
from libs.exceptions import BadStateException
from registration import settings as reg_settings
from registration.helpers import forget_registration_of_deleted_thread, handle_archived_registration_thread
from registration.models import Registration, RegistrationStatus
from registration.ui.citizen_application_panel import registration_panel
from registration.ui.recruiter_select_panel import registration_recruiter_panel

STATUS_TAGS = {
    RegistrationStatus.ACCEPTED: reg_settings.ACCEPTED_TAG,
    RegistrationStatus.PENDING: reg_settings.PENDING_TAG,
    RegistrationStatus.REJECTED: reg_settings.REJECTED_TAG,
}
CITIZENSHIP_TAGS = {
    Citizenship.CITIZEN: reg_settings.CITIZEN_TAG,
    Citizenship.RESIDENT: reg_settings.RESIDENCY_TAG,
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

    thread = await get_channel(registration.thread_id)
    if thread is None:
        # The thread was deleted while the bot wasn't watching (e.g. offline).
        await forget_registration_of_deleted_thread(registration)
        return

    if isinstance(thread, discord.Thread) and thread.archived:
        # Archived while the bot wasn't watching: closed by a person, or idle and reopened.
        if await handle_archived_registration_thread(registration, thread, thread.archive_timestamp):
            return

    try:
        message = await thread.fetch_message(registration.message_id)
    except discord.NotFound:
        return

    await message.edit(**msg)
    await update_recruiter_message(registration)
    if (
        tags
        and isinstance(message.channel, discord.Thread)
        and set(message.channel.applied_tags) != set(tags)
    ):
        await message.channel.edit(applied_tags=tags)


async def update_recruiter_message(registration: Registration) -> None:
    if registration.thread_id is None:
        return

    message = await _existing_recruiter_message(registration)
    msg = await registration_recruiter_panel(registration)
    if message is not None:
        await message.edit(**msg)
        return

    channel = await get_channel(registration.thread_id)
    if isinstance(channel, discord.Thread):
        recruiter_message = await channel.send(**msg)
        registration.recruiter_message_id = recruiter_message.id
        if registration.status == RegistrationStatus.PENDING:
            await registration.save(update_fields=["data"])


async def _get_channel() -> discord.ForumChannel:
    if reg_settings.FORUM.value is None:
        raise BadStateException("Registration forum is not configured.")

    channel = await get_channel(reg_settings.FORUM.value)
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
        STATUS_TAGS[registration.status].value,
        tag.value if (tag := CITIZENSHIP_TAGS.get(registration.citizenship_type)) else None,
    ]
    return [
        tag
        for tag_id in tag_ids if tag_id is not None
        for tag in [_forum_tag_by_id(channel, tag_id)] if tag
    ]


def _forum_tag_by_id(channel: discord.ForumChannel, tag_id: int) -> discord.ForumTag | None:
    return next((tag for tag in channel.available_tags if tag.id == tag_id), None)
