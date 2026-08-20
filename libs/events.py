import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

log = logging.getLogger(__name__)

@dataclass(frozen=True)
class Event:
    action: str
    obj: object
    previous: object | None = None

EventHandler = Callable[[Event], Awaitable[None]]

class EventHook:
    def __init__(self, name: str):
        self.name = name
        self._handlers: list[EventHandler] = []

    def subscribe(self, handler: EventHandler) -> EventHandler:
        self._handlers.append(handler)
        return handler

    def unsubscribe(self, handler: EventHandler) -> None:
        self._handlers.remove(handler)

    async def emit(self, event: Event) -> None:
        for handler in tuple(self._handlers):
            try:
                await handler(event)
            except Exception:
                log.exception("Event handler failed: %s -> %s", self.name, handler)


class EventBus:
    def __init__(self) -> None:
        self._hooks: dict[str, EventHook] = {}

    def hook(self, kind: str) -> EventHook:
        if kind not in self._hooks:
            self._hooks[kind] = EventHook(kind)

        return self._hooks[kind]

    def subscribe(self, kind: str, handler: EventHandler) -> EventHandler:
        return self.hook(kind).subscribe(handler)

    def unsubscribe(self, kind: str, handler: EventHandler) -> None:
        self.hook(kind).unsubscribe(handler)

    async def emit(self, kind: str, event: Event) -> None:
        await self.hook(kind).emit(event)
