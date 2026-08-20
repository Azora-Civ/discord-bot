from typing import TYPE_CHECKING

from libs.exceptions import NotFoundException
from tracks.models import RoleTrack

if TYPE_CHECKING:
    from libs.database import Database


class TrackService:
    def __init__(self, db: "Database"):
        self.db = db

    async def set(self, track: RoleTrack) -> None:
        await self.db.role_tracks.set(track)

    async def list_tracks(self) -> list[RoleTrack]:
        return await self.db.role_tracks.fetch_all()

    async def get_track(self, name: str) -> RoleTrack:
        track = await self.db.role_tracks.find_by_name(name.strip())
        if track is None:
            raise NotFoundException(f"Couldn't find track: {name}.")
        return track
