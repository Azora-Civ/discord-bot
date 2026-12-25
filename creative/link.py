"""The connection with the creative server's plugin.

The plugin connects to a WebSocket here and sends snapshots of who has access. The bot can only ask it to change
someone's level. Messages are JSON objects with a "type":
- plugin -> bot: "snapshot" (see Snapshot) and "result" {id, error}
- bot -> plugin: "set" {id, uuid, name, level}
"""

import asyncio
import hmac
import itertools
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from aiohttp import WSMsgType, web

from creative.models import Level
from libs.log_channel import LIFECYCLE, report

log = logging.getLogger(__name__)

HEARTBEAT_SECONDS = 20
RESULT_TIMEOUT_SECONDS = 40


class ChangeFailed(Exception):
    """The server did not make a change. The message says why."""


@dataclass
class Player:
    uuid: str
    name: str
    level: Level


@dataclass
class Snapshot:
    """What the server last reported."""

    received_at: datetime
    version: str
    online_mode: bool
    whitelist_enabled: bool
    levels_known: bool  # False without LuckPerms: everyone then looks like a spectator
    problems: list[str]
    online: list[str]  # names
    players: dict[str, Player]  # everyone whitelisted, by uuid

    @classmethod
    def parse(cls, data: dict) -> "Snapshot":
        received_at = data.get("receivedAt")
        return cls(
            received_at=datetime.fromisoformat(received_at) if received_at else datetime.now(UTC),
            version=data["version"],
            online_mode=data["onlineMode"],
            whitelist_enabled=data["whitelistEnabled"],
            levels_known=data["levelsKnown"],
            problems=data["problems"],
            online=data["online"],
            players={
                player["uuid"]: Player(player["uuid"], player["name"], Level[player["level"]])
                for player in data["players"]
            },
        )

    def to_json(self) -> dict:
        """The inverse of parse(), to remember it across restarts."""
        return {
            "receivedAt": self.received_at.isoformat(),
            "version": self.version,
            "onlineMode": self.online_mode,
            "whitelistEnabled": self.whitelist_enabled,
            "levelsKnown": self.levels_known,
            "problems": self.problems,
            "online": self.online,
            "players": [
                {"uuid": player.uuid, "name": player.name, "level": player.level.name}
                for player in self.players.values()
            ],
        }


class CreativeLink:
    def __init__(self, token: str, host: str, port: int, on_snapshot: Callable[[], None]):
        self.snapshot: Snapshot | None = None
        self.port = port
        self._token = token
        self._host = host
        self._on_snapshot = on_snapshot
        self._runner: web.AppRunner | None = None
        self._socket: web.WebSocketResponse | None = None
        self._ids = itertools.count(1)
        self._results: dict[int, asyncio.Future] = {}

    @property
    def enabled(self) -> bool:
        return self._runner is not None

    @property
    def connected(self) -> bool:
        """Whether the server is connected and has reported who has access."""
        return self._socket is not None and not self._socket.closed and self.snapshot is not None

    async def start(self) -> None:
        if not self._token:
            log.info("CREATIVE_LINK_TOKEN is not set; the creative server link is off")
            return
        app = web.Application()
        app.router.add_get("/creative", self._handle)
        runner = web.AppRunner(app, access_log=None)
        await runner.setup()
        try:
            await web.TCPSite(runner, self._host, self.port).start()
        except OSError as error:
            log.warning("The creative server link could not use %s:%d: %s", self._host, self.port, error)
            await runner.cleanup()
            return
        self._runner = runner
        log.info("Waiting for the creative server on %s:%d", self._host, self.port)

    async def stop(self) -> None:
        socket, self._socket = self._socket, None
        if socket is not None:
            await socket.close()
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None

    async def set_level(self, uuid: str, name: str, level: Level) -> None:
        """Change someone's level and wait until the server has done it."""
        socket = self._socket
        if socket is None:
            raise ChangeFailed("The creative server is not connected.")

        request_id = next(self._ids)
        result = self._results[request_id] = asyncio.get_running_loop().create_future()
        try:
            await socket.send_json(
                {"type": "set", "id": request_id, "uuid": uuid, "name": name, "level": level.name}
            )
            error = await asyncio.wait_for(result, RESULT_TIMEOUT_SECONDS)
        except (ConnectionError, TimeoutError) as failure:
            raise ChangeFailed("The creative server did not answer.") from failure
        finally:
            del self._results[request_id]
        if error:
            raise ChangeFailed(error)

    async def _handle(self, request: web.Request) -> web.StreamResponse:
        given = request.headers.get("Authorization", "")
        if not hmac.compare_digest(given.encode(), f"Bearer {self._token}".encode()):
            log.info("Refused a creative server connection with a wrong token")
            return web.Response(status=401)

        socket = web.WebSocketResponse(heartbeat=HEARTBEAT_SECONDS)
        await socket.prepare(request)
        previous, self._socket = self._socket, socket
        self.snapshot = None  # wait for a new one before changing anything
        if previous is not None:
            await previous.close()
        report("Creative server connected", colour=LIFECYCLE)

        try:
            async for message in socket:
                if message.type == WSMsgType.TEXT:
                    self._receive(json.loads(message.data))
        except (KeyError, TypeError, ValueError):
            log.exception("The creative server sent something unreadable")
        finally:
            if self._socket is socket:
                self._socket = None
                for result in self._results.values():
                    if not result.done():
                        result.set_exception(ConnectionResetError())
                report("Creative server disconnected", colour=LIFECYCLE)
        return socket

    def _receive(self, message: dict) -> None:
        if message["type"] == "snapshot":
            self.snapshot = Snapshot.parse(message)
            self._on_snapshot()
        elif message["type"] == "result":
            result = self._results.get(message["id"])
            if result is not None and not result.done():
                result.set_result(message.get("error"))
