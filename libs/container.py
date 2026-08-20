from dataclasses import dataclass

from citizens.service import CitizenService
from farms.service import FarmService
from libs.database import Database
from libs.events import EventBus
from permissions.service import PermissionService
from registration.service import RegistrationService
from tracks.service import TrackService


@dataclass(frozen=True)
class ServiceContainer:
    db: Database
    events: EventBus
    citizens: CitizenService
    registrations: RegistrationService
    permissions: PermissionService
    farms: FarmService
    tracks: TrackService

    @classmethod
    def create(cls, db: Database) -> "ServiceContainer":
        events = EventBus()
        citizens = CitizenService(db, events)
        registrations = RegistrationService(db, citizens, events)
        permissions = PermissionService(db, events)
        farms = FarmService(db, events)
        tracks = TrackService(db)
        return cls(
            db=db,
            events=events,
            citizens=citizens,
            registrations=registrations,
            permissions=permissions,
            farms=farms,
            tracks=tracks,
        )
