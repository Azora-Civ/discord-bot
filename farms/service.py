from typing import TYPE_CHECKING

from farms.models import Farm
from libs.events import EventBus, FarmChangedEvent

if TYPE_CHECKING:
    from libs.database import Database


class FarmService:
    def __init__(self, db: "Database", events: EventBus | None = None):
        self.db = db
        self.events = events or EventBus()
        self.on_farm_changed = self.events.hook(FarmChangedEvent)

    async def fetch_all(self) -> list[Farm]:
        return await self.db.farms.fetch_all()

    async def find_by_name(self, name: str) -> Farm | None:
        return await self.db.farms.find_by_name(name)

    async def set(self, farm: Farm) -> None:
        await self.db.farms.set(farm)

    async def delete_by_name(self, name: str) -> bool:
        return await self.db.farms.delete_by_name(name)

    async def update_started_time(
        self,
        name: str,
        started_time: int,
        *,
        last_farmed_by: str | None = None,
        source: str = "farm_started",
    ) -> bool:
        updated = await self.db.farms.update_started_time(name, started_time, last_farmed_by=last_farmed_by)
        if updated:
            await self.publish_changed(name, source=source)
        return updated

    async def update_finished_time(
        self,
        name: str,
        finished_time: int,
        *,
        last_farmed_by: str | None = None,
        source: str = "farm_finished",
    ) -> bool:
        updated = await self.db.farms.update_finished_time(name, finished_time, last_farmed_by=last_farmed_by)
        if updated:
            await self.publish_changed(name, source=source)
        return updated

    async def publish_changed(self, farm_name: str, *, source: str | None = None) -> None:
        await self.events.emit(FarmChangedEvent(farm_name=farm_name, source=source))
