import logging

from citizens.helpers import sync_citizen_member
from libs.events import CitizenChangedEvent, CitizenChangeKind

log = logging.getLogger(__name__)


class CitizenDiscordSyncSubscriber:
    def __init__(self, bot):
        self.bot = bot

    async def handle_citizen_changed(self, event: CitizenChangedEvent) -> None:
        if event.kind == CitizenChangeKind.ACTIVITY:
            return

        if event.previous and event.previous.user_id != event.citizen.user_id:
            await sync_citizen_member(self.bot, event.previous.user_id, None, log=log)

        citizen = None if event.kind == CitizenChangeKind.DELETED else event.citizen
        await sync_citizen_member(
            self.bot,
            event.citizen.user_id,
            citizen,
            log=log,
            sync_nickname=event.kind == CitizenChangeKind.CREATED and event.source == "registration_accepted",
        )


def register_event_subscribers(bot) -> None:
    if getattr(bot, "_event_subscribers_registered", False):
        return

    bot._event_subscribers_registered = True
    bot._event_subscribers = [
        CitizenDiscordSyncSubscriber(bot),
    ]
    bot.events.subscribe(CitizenChangedEvent, bot._event_subscribers[0].handle_citizen_changed)
