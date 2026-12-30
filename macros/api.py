"""The HTTP API that the macros use: run.js, and the bot in the game (lib/api.js there).
Reached from the internet through a Cloudflare Tunnel.

- GET  /v1/updater.js                   the code that does the rest, for anyone (run.js itself is only a starter)

Every other request has the header "X-Account": the uuid of the player's Minecraft account. Answers are JSON, with an
"error" to show to the player when something is wrong.

- POST /v1/link                         start signing in -> {ticket, say}; run.js says `say` in chat
- GET  /v1/link            (ticket)     202 while waiting for the code to come in through Kira, then {key}, once
- GET  /v1/release?channel=beta  (key)  {version, sha256} of the newest release; "X-Version" is the installed one
- GET  /v1/release/{version}/bot.zip (key)
- GET  /v1/farms                  (key)  {farms: [{name, layers, ready}]}: layers there are, and can be harvested

The ticket or key goes in "Authorization: Bearer ...". 401: sign in (again). 403: no access. 503: try again later.
Requests can't change anything else: people are managed with Discord commands.
"""

import asyncio
import ipaddress
import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import UUID

from aiohttp import web

from farms.stats import ready_layers
from macros.access import Unavailable, refusal
from macros.linking import TooManyPending
from macros.mirror import CHANNELS, VERSION_REGEX

if TYPE_CHECKING:
    from macros.manager import MacrosManager

log = logging.getLogger(__name__)

UPDATER = Path(__file__).with_name("updater.js")
MAX_BODY_BYTES = 4 * 1024
MAX_CONCURRENT = 20
REQUEST_TIMEOUT_SECONDS = 15
REQUESTS_PER_MINUTE = 90  # per address; waiting for a sign-in takes 30
SIGN_INS_PER_MINUTE = 5  # per address
KEY_REQUESTS_PER_MINUTE = 60


class RateLimiter:
    """Counts per key in fixed windows of a minute."""

    WINDOW_SECONDS = 60
    MAX_KEYS = 10_000  # so a flood from many addresses can't fill the memory

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic):
        self._limit = limit
        self._clock = clock
        self._window = 0
        self._counts: dict[str, int] = {}

    def allow(self, key: str) -> bool:
        window = int(self._clock() // self.WINDOW_SECONDS)
        if window != self._window:
            self._window = window
            self._counts.clear()
        if key not in self._counts and len(self._counts) >= self.MAX_KEYS:
            return False
        self._counts[key] = self._counts.get(key, 0) + 1
        return self._counts[key] <= self._limit


def client_address(request: web.Request) -> str:
    """Who is asking. Only the tunnel can reach the port, so its header can be trusted."""
    raw = request.headers.get("CF-Connecting-IP") or request.remote or ""
    try:
        address = ipaddress.ip_address(raw)
    except ValueError:
        return "unknown"
    if address.version == 6:  # one connection has a whole /64
        return str(ipaddress.ip_network((address, 64), strict=False))
    return str(address)


def error(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status)


class MacrosApi:
    def __init__(self, manager: "MacrosManager", host: str, port: int):
        self._manager = manager
        self._host = host
        self._port = port
        self._runner: web.AppRunner | None = None
        self._active = 0
        self._updater = UPDATER.read_text(encoding="utf-8")
        self._requests = RateLimiter(REQUESTS_PER_MINUTE)
        self._sign_ins = RateLimiter(SIGN_INS_PER_MINUTE)
        self._key_requests = RateLimiter(KEY_REQUESTS_PER_MINUTE)

    @property
    def running(self) -> bool:
        return self._runner is not None

    def application(self) -> web.Application:
        app = web.Application(client_max_size=MAX_BODY_BYTES, middlewares=[self._guard])
        app.router.add_get("/v1/updater.js", self._get_updater)
        app.router.add_post("/v1/link", self._start_link)
        app.router.add_get("/v1/link", self._finish_link)
        app.router.add_get("/v1/release", self._release)
        app.router.add_get("/v1/release/{version}/bot.zip", self._zip)
        app.router.add_get("/v1/farms", self._farms)
        return app

    async def start(self) -> None:
        if self._runner is not None:
            return
        runner = web.AppRunner(self.application(), access_log=None, shutdown_timeout=5)
        await runner.setup()
        try:
            await web.TCPSite(runner, self._host, self._port).start()
        except OSError as failure:
            log.warning("The macros API could not use %s:%d: %s", self._host, self._port, failure)
            await runner.cleanup()
            return
        self._runner = runner
        log.info("The macros API listens on %s:%d", self._host, self._port)

    async def stop(self) -> None:
        if self._runner is not None:
            runner, self._runner = self._runner, None
            await runner.cleanup()

    # ===== Requests =====
    @web.middleware
    async def _guard(self, request: web.Request, handler) -> web.StreamResponse:
        if self._active >= MAX_CONCURRENT:
            response = error(503, "Azora's server is busy. Try again in a minute.")
        elif not self._requests.allow(client_address(request)):
            response = error(429, "Too many requests. Try again in a minute.")
        else:
            self._active += 1
            try:
                async with asyncio.timeout(REQUEST_TIMEOUT_SECONDS):
                    response = await handler(request)
            except web.HTTPException as failure:  # such as an unknown address
                response = error(failure.status, failure.reason)
            except (Unavailable, TimeoutError):
                response = error(503, "Azora's bot can't check your access right now. Try again in a minute.")
            except Exception:
                log.exception("A macros API request failed")
                response = error(500, "Something went wrong in Azora's bot.")
            finally:
                self._active -= 1
        response.headers["Cache-Control"] = "no-store"
        return response

    async def _get_updater(self, request: web.Request) -> web.Response:
        return web.Response(text=self._updater, content_type="text/javascript", charset="utf-8")

    async def _start_link(self, request: web.Request) -> web.Response:
        account = _account(request)
        if not self._sign_ins.allow(client_address(request)):
            return error(429, "Too many sign-ins. Try again in a minute.")
        try:
            ticket, say = self._manager.start_link(account)
        except TooManyPending:
            return error(503, "Too many people are signing in. Try again in a minute.")
        return web.json_response({"ticket": ticket, "say": say})

    async def _finish_link(self, request: web.Request) -> web.Response:
        pending = self._manager.links.check(_secret(request))
        if pending is None:
            return error(410, "The sign-in expired. Try again.")
        if not pending.claimed:
            return web.json_response({}, status=202)
        if pending.refusal is not None:
            return error(403, pending.refusal)
        return web.json_response({"key": await self._manager.create_key(pending)})

    async def _release(self, request: web.Request) -> web.Response:
        channel = request.query.get("channel")
        if channel not in CHANNELS:
            return error(400, "Unknown channel.")
        if (refused := await self._authorize(request)) is not None:
            return refused
        release = self._manager.mirror.latest(channel)
        if release is None:
            return error(503, f"There is no {channel} version available yet.")
        return web.json_response({"version": release.version, "sha256": release.sha256})

    async def _zip(self, request: web.Request) -> web.Response:
        if (refused := await self._authorize(request)) is not None:
            return refused
        data = self._manager.mirror.zip(request.match_info["version"])
        if data is None:
            return error(404, "That version is not available.")
        return web.Response(body=data, content_type="application/zip")

    async def _farms(self, request: web.Request) -> web.Response:
        if (refused := await self._authorize(request)) is not None:
            return refused
        return web.json_response({"farms": [
            {"name": name, "layers": layers, "ready": ready} for name, layers, ready in await ready_layers()
        ]})

    async def _authorize(self, request: web.Request) -> web.Response | None:
        """An error response, or None if they may continue."""
        account = _account(request)
        installed = request.headers.get("X-Version", "")
        key = await self._manager.use_key(
            _secret(request), account, installed if VERSION_REGEX.fullmatch(installed) else None
        )
        if key is None:
            return error(401, "You need to sign in again.")
        if not self._key_requests.allow(str(key.id)):
            return error(429, "Too many requests. Try again in a minute.")
        reason = await refusal(key.citizen)
        return None if reason is None else error(403, reason)


def _account(request: web.Request) -> str:
    try:
        return str(UUID(request.headers.get("X-Account", "")))
    except ValueError:
        raise web.HTTPBadRequest(reason="Missing Minecraft account") from None


def _secret(request: web.Request) -> str:
    scheme, _, secret = request.headers.get("Authorization", "").partition(" ")
    if scheme != "Bearer" or not 20 <= len(secret) <= 100:
        raise web.HTTPUnauthorized(reason="You need to sign in")
    return secret
