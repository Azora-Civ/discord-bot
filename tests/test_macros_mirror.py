import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import aiohttp
from aiohttp import web

from macros import mirror as mirror_module
from macros.mirror import MAX_WAIT_SECONDS, POLL_SECONDS, Mirror, version_key


class FakeGitHub:
    """Serves releases the way GitHub does, including the redirect for downloads."""

    def __init__(self):
        self.releases: list[tuple[str, bytes]] = []
        self.status = 200
        self.damaged: set[str] = set()
        self.downloads: list[str] = []
        self.not_modified = 0

    def _list(self):
        return [
            {
                "tag_name": version,
                "draft": False,
                "prerelease": "-" in version,
                "assets": [] if data is None else [{
                    "id": index,
                    "name": "bot.zip",
                    "state": "uploaded",
                    "digest": "sha256:" + hashlib.sha256(data).hexdigest(),
                }],
            }
            for index, (version, data) in enumerate(self.releases)
        ]

    async def list(self, request):
        if self.status != 200:
            return web.Response(status=self.status, headers={"Retry-After": "120"})
        etag = f'"{hash(str(self._list()))}"'
        if request.headers.get("If-None-Match") == etag:
            self.not_modified += 1
            return web.Response(status=304)
        return web.json_response(self._list(), headers={"ETag": etag})

    async def asset(self, request):
        raise web.HTTPFound(f"/storage/{request.match_info['id']}")

    async def storage(self, request):
        version, data = self.releases[int(request.match_info["id"])]
        self.downloads.append(version)
        return web.Response(body=b"damaged" if version in self.damaged else data)


class MirrorTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.github = FakeGitHub()
        app = web.Application()
        app.router.add_get("/releases", self.github.list)
        app.router.add_get("/releases/assets/{id}", self.github.asset)
        app.router.add_get("/storage/{id}", self.github.storage)
        self.runner = web.AppRunner(app)
        await self.runner.setup()
        site = web.TCPSite(self.runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        patches = [
            mock.patch.object(mirror_module, "API_URL", f"http://127.0.0.1:{port}"),
            mock.patch.object(mirror_module, "report"),
        ]
        self.report = [patch.start() for patch in patches][1]
        for patch in patches:
            self.addCleanup(patch.stop)
        self.addAsyncCleanup(self.runner.cleanup)

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.mirror = Mirror("token", self.folder)
        self.session = aiohttp.ClientSession()
        self.addAsyncCleanup(self.session.close)

    def newest(self, mirror=None):
        mirror = mirror or self.mirror
        return tuple(r.version if (r := mirror.latest(channel)) else None for channel in ("release", "beta"))

    async def step(self):
        return await self.mirror._step(self.session)

    async def test_channels_and_304(self):
        self.github.releases = [("v2.3.0-beta.2", b"b2"), ("v2.3.0-beta.10", b"b10"), ("v2.2.2", b"r")]
        self.assertEqual(await self.step(), POLL_SECONDS)
        self.assertEqual(self.newest(), ("v2.2.2", "v2.3.0-beta.10"))
        self.assertEqual(self.mirror.zip("v2.3.0-beta.10"), b"b10")
        await self.step()
        self.assertEqual(self.github.not_modified, 1)
        self.assertEqual(len(self.github.downloads), 3)

        self.github.releases.append(("v2.3.0", b"final"))
        await self.step()
        self.assertEqual(self.newest(), ("v2.3.0", "v2.3.0"))
        self.assertEqual(len(self.github.downloads), 4)

    async def test_skips_unusable(self):
        self.github.releases = [("v9.0.0", None), ("nightly", b"n"), ("v1.0.0", b"ok")]
        await self.step()
        self.assertEqual(self.newest(), ("v1.0.0", "v1.0.0"))

    async def test_damaged_download_keeps_previous_and_retries(self):
        self.github.releases = [("v1.0.0", b"1")]
        await self.step()
        self.github.releases.append(("v1.1.0", b"2"))
        self.github.damaged = {"v1.1.0"}
        await self.step()
        self.assertEqual(self.newest(), ("v1.0.0", "v1.0.0"))
        self.assertIn("damaged", self.mirror.problem)
        self.github.damaged = set()
        await self.step()
        self.assertEqual(self.newest(), ("v1.1.0", "v1.1.0"))
        self.assertIsNone(self.mirror.problem)

    async def test_deleted_release_goes_back(self):
        self.github.releases = [("v1.0.0", b"1"), ("v1.1.0", b"2"), ("v1.2.0", b"3")]
        await self.step()
        self.github.releases = self.github.releases[:1]  # also one that was not kept
        await self.step()
        self.assertEqual(self.newest(), ("v1.0.0", "v1.0.0"))

    async def test_remade_release_is_downloaded_again(self):
        self.github.releases = [("v1.0.0", b"old")]
        await self.step()
        self.github.releases = [("v1.0.0", b"new")]
        await self.step()
        self.assertEqual(self.mirror.zip("v1.0.0"), b"new")

    async def test_empty_list_keeps_what_there_is(self):
        self.github.releases = [("v1.0.0", b"1")]
        await self.step()
        self.github.releases = []
        await self.step()
        self.assertEqual(self.newest(), ("v1.0.0", "v1.0.0"))

    async def test_outage(self):
        self.github.releases = [("v1.0.0", b"1")]
        await self.step()
        self.github.status = 500
        waits = [await self.step() for _ in range(8)]
        self.assertEqual(waits[0], 120)  # Retry-After
        self.assertEqual(waits[-1], MAX_WAIT_SECONDS)
        self.assertEqual(self.report.call_count, 1)
        self.assertEqual(self.newest(), ("v1.0.0", "v1.0.0"))
        self.github.status = 200
        self.assertEqual(await self.step(), POLL_SECONDS)
        self.assertEqual(self.report.call_count, 2)

    async def test_expired_token_is_reported_at_once(self):
        self.github.status = 401
        await self.step()
        self.assertEqual(self.report.call_count, 1)

    async def test_restart_from_disk(self):
        self.github.releases = [("v1.0.0", b"1"), ("v1.1.0-beta.1", b"2")]
        await self.step()
        (self.folder / "v1.1.0-beta.1.zip").write_bytes(b"changed")
        restarted = Mirror("token", self.folder)
        restarted._load()
        self.assertEqual(self.newest(restarted), ("v1.0.0", "v1.0.0"))


class VersionTest(unittest.TestCase):
    def test_order(self):
        versions = ["v2.2.2", "v2.3.0-beta.2", "v2.3.0-beta.10", "v2.3.0", "v2.10.0"]
        self.assertEqual(sorted(reversed(versions), key=version_key), versions)

    def test_no_paths(self):
        for bad in ("../v1.0.0", "v1.0.0/..", "v1.0", "v1.0.0\n"):
            with self.assertRaises(ValueError):
                version_key(bad)
