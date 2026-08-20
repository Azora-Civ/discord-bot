from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

from citizens.models import Citizen, Citizenship
from libs.events import CitizenChangedEvent, CitizenChangeKind, EventBus
from libs.exceptions import BadRequestException, NotFoundException

if TYPE_CHECKING:
    from libs.database import Database


class CitizenService:
    def __init__(self, db: "Database", events: EventBus | None = None):
        self.db = db
        self.events = events or EventBus()
        self.on_citizen_changed = self.events.hook(CitizenChangedEvent)

    @property
    def repo(self):
        return self.db.citizens

    async def create_citizen(
        self,
        citizen: Citizen,
        *,
        source: str | None = None,
    ) -> Citizen:
        citizen.in_game_name = citizen.in_game_name.strip()
        if not citizen.in_game_name:
            raise BadRequestException("In-game name cannot be empty.")

        if await self.repo.fetch_by_ign(citizen.in_game_name) is not None:
            raise BadRequestException("That in-game name already belongs to another citizen.")

        if citizen.user_id is not None and await self.repo.fetch_by_user_id(citizen.user_id) is not None:
            raise BadRequestException("That Discord user already belongs to another citizen.")

        citizen.id = await self.repo.create(citizen)
        await self.on_citizen_changed.emit(
            CitizenChangedEvent(
                kind=CitizenChangeKind.CREATED,
                citizen=citizen,
                source=source,
            )
        )
        return citizen

    async def list_citizens(
        self,
        ign: str | None = None,
        last_online_since: int = 3650,
        last_online_until: int = -1,
        has_discord: bool | None = None,
    ) -> list[Citizen]:
        if last_online_since < last_online_until:
            raise BadRequestException("Last online since must be greater than or equal to last online until.")

        citizens = await self.repo.fetch_all()

        if ign is not None and ign.strip():
            needle = ign.strip().casefold()
            citizens = [citizen for citizen in citizens if needle in citizen.in_game_name.casefold()]

        now = datetime.now(UTC)
        lower_bound = now - timedelta(days=last_online_since)
        upper_bound = now - timedelta(days=last_online_until)
        citizens = [
            citizen
            for citizen in citizens
            if lower_bound <= _aware(citizen.last_online) <= upper_bound
        ]

        if has_discord is not None:
            citizens = [citizen for citizen in citizens if (citizen.user_id is not None) == has_discord]

        return citizens

    async def get_citizen(
        self,
        *,
        citizen_id: int | None = None,
        ign: str | None = None,
        user_id: int | None = None,
    ) -> Citizen:
        citizen = None

        if citizen_id is not None:
            citizen = await self.repo.fetch_by_id(citizen_id)
        elif ign is not None:
            citizen = await self.repo.fetch_by_ign(ign)
        elif user_id is not None:
            citizen = await self.repo.fetch_by_user_id(user_id)

        if citizen is None:
            raise NotFoundException("Citizen not found.")

        return citizen

    async def update_citizen(
        self,
        citizen: Citizen,
        *,
        in_game_name: str,
        user_id: int | None,
        citizenship: Citizenship,
    ) -> Citizen:
        if citizen.id is None:
            raise BadRequestException("Cannot update a citizen without an id.")

        in_game_name = in_game_name.strip()
        if not in_game_name:
            raise BadRequestException("In-game name cannot be empty.")

        ign_conflict = await self.repo.fetch_by_ign(in_game_name)
        if ign_conflict is not None and ign_conflict.id != citizen.id:
            raise BadRequestException("That in-game name already belongs to another citizen.")

        if user_id is not None:
            user_conflict = await self.repo.fetch_by_user_id(user_id)
            if user_conflict is not None and user_conflict.id != citizen.id:
                raise BadRequestException("That Discord user already belongs to another citizen.")

        previous = replace(citizen)

        citizen.in_game_name = in_game_name
        citizen.user_id = user_id
        citizen.citizenship = citizenship
        await self.repo.update(citizen)
        await self.on_citizen_changed.emit(
            CitizenChangedEvent(
                kind=CitizenChangeKind.UPDATED,
                citizen=citizen,
                previous=previous,
                source="citizen_updated",
            )
        )
        return citizen

    async def remove_citizen(self, citizen_id: int) -> Citizen:
        citizen = await self.get_citizen(citizen_id=citizen_id)
        await self.repo.delete(citizen_id)
        await self.on_citizen_changed.emit(
            CitizenChangedEvent(
                kind=CitizenChangeKind.DELETED,
                citizen=citizen,
                previous=citizen,
                source="citizen_removed",
            )
        )
        return citizen

    async def hit_snitch(self, ign: str) -> Citizen | None:
        citizen = await self.repo.fetch_by_ign(ign)
        if citizen is None:
            return None

        citizen.last_online = datetime.now(UTC)
        await self.repo.update(citizen)
        await self.on_citizen_changed.emit(
            CitizenChangedEvent(
                kind=CitizenChangeKind.ACTIVITY,
                citizen=citizen,
                source="snitch_hit",
            )
        )
        return citizen

    async def add_recruitment(self, citizen: Citizen, *, source: str | None = None) -> Citizen:
        if citizen.id is None:
            raise BadRequestException("Cannot update a citizen without an id.")

        previous = replace(citizen, data=replace(citizen.data))
        citizen.data.recruitments += 1
        await self.repo.update(citizen)
        await self.on_citizen_changed.emit(
            CitizenChangedEvent(
                kind=CitizenChangeKind.UPDATED,
                citizen=citizen,
                previous=previous,
                source=source,
            )
        )
        return citizen

    async def stats(self, active_days: int = 14) -> tuple[int, int]:
        if active_days < 1:
            raise BadRequestException("Active days must be at least 1.")

        citizens = await self.repo.fetch_all()
        cutoff = datetime.now(UTC) - timedelta(days=active_days)
        active = [citizen for citizen in citizens if _aware(citizen.last_online) >= cutoff]
        return len(citizens), len(active)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value
