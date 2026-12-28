"""Keeps a copy of the newest macros releases of the private GitHub repo.

One loop asks GitHub for the list of releases. An unchanged list answers 304, which does not count towards the rate
limit. Players only ever get what is in memory, so they never cause a request to GitHub. The copy on disk is for
restarts while GitHub is down.
"""

import asyncio
import hashlib
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import aiohttp

from libs.log_channel import AUTOMATIC, WARNING, report

log = logging.getLogger(__name__)

API_URL = "https://api.github.com/repos/Azora-Civ/macros"
ASSET_NAME = "bot.zip"
POLL_SECONDS = 30
MAX_WAIT_SECONDS = 10 * 60
FAILURES_BEFORE_REPORT = 3  # a hiccup is not worth a message
MAX_ZIP_BYTES = 5 * 1024 * 1024
KEEP_PER_CHANNEL = 2  # the previous one serves whoever is downloading it, and a release that gets deleted
CHANNELS = ("release", "beta")
INDEX_FILE = "index.json"

VERSION_REGEX = re.compile(r"v(\d+)\.(\d+)\.(\d+)(?:-([a-z]+)\.(\d+))?", re.ASCII)
DIGEST_REGEX = re.compile(r"sha256:([0-9a-f]{64})")


class MirrorError(Exception):
    """GitHub could not be read. The message is for the logs channel."""

    def __init__(self, message: str, retry_after: int = 0, urgent: bool = False):
        super().__init__(message)
        self.retry_after = retry_after
        self.urgent = urgent  # won't fix itself


@dataclass(frozen=True)
class Release:
    version: str
    prerelease: bool
    asset_id: int
    sha256: str
    notes: str = field(default="", compare=False)  # its description on GitHub


def version_key(version: str) -> tuple:
    """Sorts versions from old to new: v2.3.0 comes after v2.3.0-beta.3."""
    match = VERSION_REGEX.fullmatch(version)
    if match is None:
        raise ValueError(f"Not a version: {version}")
    major, minor, patch, label, number = match.groups()
    return int(major), int(minor), int(patch), label is None, label or "", int(number or 0)


def parse_releases(data: list[dict]) -> list[Release]:
    """The usable releases, newest first. One without a (finished) zip is left out."""
    releases = []
    for item in data:
        asset = next((a for a in item["assets"] if a["name"] == ASSET_NAME and a["state"] == "uploaded"), None)
        digest = DIGEST_REGEX.fullmatch((asset or {}).get("digest") or "")
        if item["draft"] or digest is None or not VERSION_REGEX.fullmatch(item["tag_name"]):
            continue
        notes = item.get("body") or ""
        releases.append(Release(item["tag_name"], item["prerelease"], asset["id"], digest.group(1), notes))
    return sorted(releases, key=lambda release: version_key(release.version), reverse=True)


def in_channel(releases: list[Release], channel: str) -> list[Release]:
    """Beta has every release: a finished version is newer than its betas."""
    return [release for release in releases if channel == "beta" or not release.prerelease]


class Mirror:
    def __init__(
        self, token: str, directory: Path, on_checked: Callable[[list[Release]], Awaitable[None]] | None = None
    ):
        self._token = token
        self._directory = directory
        self._on_checked = on_checked  # gets what players can download, after every check
        self._etag: str | None = None
        self._releases: list[Release] = []  # the ones to keep, newest first
        self._zips: dict[str, bytes] = {}  # by version
        self._task: asyncio.Task | None = None
        self._failures = 0
        self._reported = False
        self.last_check: datetime | None = None  # the last one that worked
        self.problem: str | None = None

    # ===== What players get =====
    def latest(self, channel: str) -> Release | None:
        return next((r for r in in_channel(self._releases, channel) if r.version in self._zips), None)

    def available(self) -> list[Release]:
        """What players can download, newest first."""
        return [release for release in self._releases if release.version in self._zips]

    def zip(self, version: str) -> bytes | None:
        return self._zips.get(version)

    # ===== Lifecycle =====
    def start(self) -> None:
        self._load()
        self._task = asyncio.create_task(self._loop(), name="macros-mirror")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None

    async def _loop(self) -> None:
        headers = {"Authorization": f"Bearer {self._token}", "X-GitHub-Api-Version": "2022-11-28"}
        async with aiohttp.ClientSession(headers=headers, timeout=aiohttp.ClientTimeout(total=30)) as session:
            while True:
                wait = await self._step(session)
                if self._on_checked is not None:
                    try:
                        await self._on_checked(self.available())
                    except Exception:  # keep the loop alive
                        log.exception("Announcing new macros failed")
                await asyncio.sleep(wait)

    async def _step(self, session: aiohttp.ClientSession) -> float:
        """Check once. Returns how long to wait for the next check."""
        try:
            await self.refresh(session)
        except MirrorError as error:
            return self._failed(str(error), error.retry_after, error.urgent)
        except (aiohttp.ClientError, TimeoutError) as error:
            return self._failed(f"GitHub can't be reached: {type(error).__name__}")
        except Exception as error:  # keep the loop alive
            log.exception("Checking for new macros failed")
            return self._failed(f"Unexpected error: {type(error).__name__}")

        self.last_check = datetime.now(UTC)
        if self._reported:
            report("Macros updates work again", colour=AUTOMATIC)
        self.problem, self._failures, self._reported = None, 0, False
        return POLL_SECONDS

    def _failed(self, problem: str, retry_after: int = 0, urgent: bool = False) -> float:
        self.problem = problem
        self._failures += 1
        if not self._reported and (urgent or self._failures >= FAILURES_BEFORE_REPORT):
            self._reported = True
            report(
                "Macros updates are not coming in",
                f"{problem}\nPlayers get the last known version.",
                colour=WARNING,
            )
        # Capped before the power: an outage of days would otherwise make an absurdly large number.
        wait = POLL_SECONDS * 2 ** min(self._failures - 1, 5)
        return min(max(wait, retry_after), MAX_WAIT_SECONDS)

    # ===== GitHub =====
    async def refresh(self, session: aiohttp.ClientSession) -> None:
        headers = {"Accept": "application/vnd.github+json"}
        if self._etag:
            headers["If-None-Match"] = self._etag
        async with session.get(f"{API_URL}/releases", params={"per_page": "100"}, headers=headers) as response:
            if response.status == 304:
                return
            _raise_for_status(response)
            found = parse_releases(await response.json())
            etag = response.headers.get("ETag")
        if not found:  # more likely a mistake than a wish to have no macros, so keep what there is
            raise MirrorError(f"The macros repo has no release with a {ASSET_NAME}.")

        wanted = [
            release
            for release in found
            if any(release in in_channel(found, channel)[:KEEP_PER_CHANNEL] for channel in CHANNELS)
        ]
        before = {channel: self.latest(channel) for channel in CHANNELS}
        known = {release.version: release.sha256 for release in self._releases}
        zips, problem = {}, None
        for release in wanted:
            # A version that was deleted and made again has another hash.
            if release.version in self._zips and known.get(release.version) == release.sha256:
                zips[release.version] = self._zips[release.version]
                continue
            try:
                zips[release.version] = await self._download(session, release)
            except MirrorError as error:  # the others can still be used
                problem = error

        # Together and without awaiting in between, so a request never sees half of it.
        changed = wanted != self._releases or zips.keys() != self._zips.keys()
        self._releases, self._zips = wanted, zips
        if changed:  # GitHub's list also changes for other reasons, such as download counts
            self._save()
        for channel in CHANNELS:
            latest = self.latest(channel)
            if latest is not None and latest != before[channel]:
                log.info("The newest macros %s is now %s", channel, latest.version)
        if problem is not None:
            raise problem  # without keeping the ETag, so it is tried again
        self._etag = etag

    async def _download(self, session: aiohttp.ClientSession, release: Release) -> bytes:
        # Redirects to a storage server; aiohttp leaves out the token there.
        url = f"{API_URL}/releases/assets/{release.asset_id}"
        async with session.get(url, headers={"Accept": "application/octet-stream"}) as response:
            _raise_for_status(response)
            data = bytearray()
            async for chunk in response.content.iter_chunked(64 * 1024):
                data += chunk
                if len(data) > MAX_ZIP_BYTES:
                    raise MirrorError(f"The zip of {release.version} is too large.")
        if hashlib.sha256(data).hexdigest() != release.sha256:
            raise MirrorError(f"The zip of {release.version} arrived damaged.")
        return bytes(data)

    # ===== Disk =====
    def _save(self) -> None:
        try:
            self._directory.mkdir(parents=True, exist_ok=True)
            for version, data in self._zips.items():
                _write(self._directory / f"{version}.zip", data)
            _write(self._directory / INDEX_FILE, json.dumps([asdict(r) for r in self._releases]).encode())
            for path in self._directory.glob("*.zip"):
                if path.stem not in self._zips:
                    path.unlink()
        except OSError:
            log.warning("Could not save the macros releases to %s", self._directory, exc_info=True)

    def _load(self) -> None:
        try:
            stored = json.loads((self._directory / INDEX_FILE).read_text())
            releases = [Release(**item) for item in stored]
            zips = {}
            for release in releases:
                version_key(release.version)  # raises unless it is a plain version, so safe in a path
                path = self._directory / f"{release.version}.zip"
                data = path.read_bytes() if path.exists() else b""
                if hashlib.sha256(data).hexdigest() == release.sha256:
                    zips[release.version] = data
        except FileNotFoundError:
            return
        except (OSError, ValueError, TypeError):
            log.warning("Could not read the saved macros releases", exc_info=True)
            return
        self._releases, self._zips = releases, zips


def _raise_for_status(response: aiohttp.ClientResponse) -> None:
    if response.status == 200:
        return
    if response.status == 401:
        raise MirrorError("GitHub refused MACROS_GITHUB_TOKEN. It may have expired.", urgent=True)
    if response.status == 404:
        raise MirrorError("GitHub can't find the macros repo. MACROS_GITHUB_TOKEN may have no access.", urgent=True)
    retry_after = response.headers.get("Retry-After", "")
    raise MirrorError(f"GitHub answered with HTTP {response.status}.", int(retry_after) if retry_after.isdigit() else 0)


def _write(path: Path, data: bytes) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    temporary.replace(path)
