import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Generic, TypeVar

from citizens.models import Citizen
from permissions.group_model import GroupPermission
from permissions.models import Permission
from registration.models import Registration

log = logging.getLogger(__name__)

T = TypeVar("T")
EventHandler = Callable[[T], Awaitable[None]]


class EventHook(Generic[T]):
    def __init__(self, name: str):
        self.name = name
        self._handlers: list[EventHandler[T]] = []

    def subscribe(self, handler: EventHandler[T]) -> EventHandler[T]:
        self._handlers.append(handler)
        return handler

    def unsubscribe(self, handler: EventHandler[T]) -> None:
        self._handlers.remove(handler)

    async def emit(self, event: T) -> None:
        for handler in tuple(self._handlers):
            try:
                await handler(event)
            except Exception:
                log.exception("Event handler failed: %s -> %s", self.name, handler)


class EventBus:
    def __init__(self) -> None:
        self._hooks: dict[type[Any], EventHook[Any]] = {}

    def hook(self, event_type: type[T]) -> EventHook[T]:
        hook = self._hooks.get(event_type)
        if hook is None:
            hook = EventHook(event_type.__name__)
            self._hooks[event_type] = hook
        return hook

    def subscribe(self, event_type: type[T], handler: EventHandler[T]) -> EventHandler[T]:
        return self.hook(event_type).subscribe(handler)

    def unsubscribe(self, event_type: type[T], handler: EventHandler[T]) -> None:
        self.hook(event_type).unsubscribe(handler)

    async def emit(self, event: object) -> None:
        await self.hook(type(event)).emit(event)


class ChangeKind(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"


class CitizenChangeKind(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"
    ACTIVITY = "activity"


@dataclass(frozen=True)
class CitizenChangedEvent:
    kind: CitizenChangeKind
    citizen: Citizen
    previous: Citizen | None = None
    source: str | None = None


@dataclass(frozen=True)
class RegistrationChangedEvent:
    kind: ChangeKind
    registration: Registration
    previous: Registration | None = None
    source: str | None = None


@dataclass(frozen=True)
class PermissionChangedEvent:
    kind: ChangeKind
    permission: Permission
    previous: Permission | None = None
    source: str | None = None


@dataclass(frozen=True)
class GroupPermissionChangedEvent:
    kind: ChangeKind
    permission: GroupPermission
    previous: GroupPermission | None = None
    source: str | None = None


@dataclass(frozen=True)
class FarmChangedEvent:
    farm_name: str
    source: str | None = None
