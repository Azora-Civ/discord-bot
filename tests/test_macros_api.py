"""The API over real HTTP, with a real (temporary) database, and only Discord and GitHub faked."""

import os

os.environ.setdefault("DISCORD_TOKEN", "test")
os.environ.setdefault("GUILD_ID", "1")

import time
import unittest
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import mock

from aiohttp.test_utils import TestClient, TestServer

from citizens.models import Citizen, Citizenship
from config import GUILD_ID
from farms.models import Farm
from libs import settings
from libs.general_settings import KIRA_USER
from macros import access, api, manager
from macros.manager import KEY_VALID, MacrosManager
from macros.mirror import Release
from macros.models import MacroKey
from macros.settings import SIGN_IN_GROUP, USER_ROLES
from macros.ui.status import status_panel
from tests.helpers import temp_database

ACCOUNT = "069a79f4-44e9-4726-a5be-fca90e38aaf5"
OTHER_ACCOUNT = "853c80ef-3c37-49fd-aa49-938b674adae6"
ROLE = 77


class ApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await temp_database(self)

        self.members = {100: [ROLE], 101: []}
        self.bot = SimpleNamespace(is_ready=lambda: True)
        for patch in (
            mock.patch.object(access, "get_member", self._get_member),
            mock.patch.object(access.globals, "bot", self.bot),
            mock.patch.object(access.globals, "guild", SimpleNamespace(members=[])),
            mock.patch.dict(settings._values, {USER_ROLES.key: (ROLE,)}),
            mock.patch("citizens.listeners.citizen_changed.get_member", mock.AsyncMock(return_value=None)),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.report = mock.patch.object(manager, "report").start()
        self.addCleanup(mock.patch.stopall)

        self.citizen = await Citizen.create(in_game_name="Steve_1", user_id=100, citizenship=Citizenship.RESIDENT)
        await Citizen.create(in_game_name="NoRole", user_id=101, citizenship=Citizenship.CITIZEN)
        await Citizen.create(in_game_name="NoDiscord", citizenship=Citizenship.CITIZEN)

        self.manager = MacrosManager()
        release = Release("v1.0.0", False, 1, "ab" * 32)
        self.manager.mirror._releases, self.manager.mirror._zips = [release], {"v1.0.0": b"zip"}
        self.client = TestClient(TestServer(self.manager.api.application()))
        await self.client.start_server()
        self.addAsyncCleanup(self.client.close)

    async def _get_member(self, user_id):
        roles = self.members.get(user_id)
        return None if roles is None else SimpleNamespace(roles=[SimpleNamespace(id=role) for role in roles])

    async def ask(self, method, path, secret=None, account=ACCOUNT, **headers):
        if account:
            headers["X-Account"] = account
        if secret:
            headers["Authorization"] = f"Bearer {secret}"
        response = await self.client.request(method, path, headers=headers)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.status, await (response.json() if "json" in response.content_type else response.read())

    async def relay(self, name, said, author=None, guild=GUILD_ID):
        content = f"`[1:02:03]` `[AzoraFarms]` **[{name}]** {said.removeprefix('/g AzoraFarms ')}"
        await self.manager.handle_message(SimpleNamespace(
            author=SimpleNamespace(id=author or KIRA_USER.value), guild=SimpleNamespace(id=guild), content=content,
        ))

    async def sign_in(self, name=r"steve\_1"):
        _, link = await self.ask("POST", "/v1/link")
        await self.relay(name, link["say"])
        return await self.ask("GET", "/v1/link", link["ticket"])

    async def test_whole_flow(self):
        status, link = await self.ask("POST", "/v1/link")
        self.assertEqual(status, 200)
        self.assertRegex(link["say"], r"^/g AzoraFarms link: \w{6}$")
        self.assertEqual((await self.ask("GET", "/v1/link", link["ticket"]))[0], 202)
        await self.relay(r"steve\_1", link["say"])  # other casing than stored
        status, answer = await self.ask("GET", "/v1/link", link["ticket"])
        self.assertEqual(status, 200)
        key = answer["key"]
        self.assertEqual((await self.ask("GET", "/v1/link", link["ticket"]))[0], 410)

        stored = await MacroKey.get()
        self.assertNotIn(key, (stored.key_hash, stored.account))
        self.assertEqual(
            await self.ask("GET", "/v1/release?channel=beta", key, **{"X-Version": "v0.9.0"}),
            (200, {"version": "v1.0.0", "sha256": "ab" * 32}),
        )
        self.assertEqual((await MacroKey.get()).version, "v0.9.0")
        self.assertEqual(await self.ask("GET", "/v1/release/v1.0.0/bot.zip", key), (200, b"zip"))
        self.assertEqual((await self.ask("GET", "/v1/release/v6.6.6/bot.zip", key))[0], 404)
        self.assertEqual((await self.ask("GET", "/v1/release?channel=../x", key))[0], 400)

        panel = status_panel(await MacroKey.all().prefetch_related("citizen"))
        self.assertIn("1 signed in, 1 active", panel["embed"].fields[1].value)

    async def test_farms(self):
        now = int(time.time())
        place = {"posxyz": "0 0 0", "regrow_time": 1000, "farm_time": 100}
        await Farm.create(name="DF Jungle L1", started_time=now - 5100, finished_time=now - 5000, **place)
        await Farm.create(name="DF Jungle L2", started_time=now - 5000, **place)  # never said it finished
        await Farm.create(name="df jungle L3", started_time=now - 600, finished_time=now - 500, **place)
        await Farm.create(name="DF Jungle L4", started_time=now - 10, finished_time=now - 5000, **place)
        await Farm.create(name="DF Jungle L5", **place)
        await Farm.create(name="Savanna Melon", finished_time=now - 5000, **place)

        self.assertEqual((await self.ask("GET", "/v1/farms"))[0], 401)
        key = (await self.sign_in())[1]["key"]
        self.assertEqual(await self.ask("GET", "/v1/farms", key), (200, {"farms": [
            {"name": "DF Jungle", "layers": 5, "ready": 2},
            {"name": "Savanna Melon", "layers": 1, "ready": 1},
        ]}))
        self.members[100] = []
        self.assertEqual((await self.ask("GET", "/v1/farms", key))[0], 403)

    async def test_updater_is_public_and_complete(self):
        status, code = await self.ask("GET", "/v1/updater.js", account=None)
        self.assertEqual(status, 200)
        self.assertTrue(code.decode().rstrip().endswith("// end of updater"))  # run.js checks this

    async def test_refused(self):
        for name, reason in (
            ("Stranger", access.NOT_A_CITIZEN), ("NoRole", access.NO_ROLE), ("NoDiscord", access.NO_DISCORD),
        ):
            self.assertEqual(await self.sign_in(name), (403, {"error": reason}))
        self.assertEqual(await MacroKey.all().count(), 0)

    async def test_no_roles_configured_means_nobody(self):
        with mock.patch.dict(settings._values, {USER_ROLES.key: None}):
            self.assertEqual((await self.sign_in())[0], 403)

    async def test_only_kira_in_our_server(self):
        _, link = await self.ask("POST", "/v1/link")
        await self.relay("Steve_1", link["say"], author=5)
        await self.relay("Steve_1", link["say"], guild=GUILD_ID + 1)
        self.assertEqual((await self.ask("GET", "/v1/link", link["ticket"]))[0], 202)

    async def test_changed_group(self):
        with mock.patch.dict(settings._values, {SIGN_IN_GROUP.key: "Other"}):
            _, link = await self.ask("POST", "/v1/link")
            self.assertTrue(link["say"].startswith("/g Other link: "))
            await self.relay("Steve_1", link["say"].replace("Other", "AzoraFarms"))
            self.assertEqual((await self.ask("GET", "/v1/link", link["ticket"]))[0], 202)

    async def test_without_a_valid_key(self):
        for path in ("/v1/release?channel=beta", "/v1/release/v1.0.0/bot.zip"):
            self.assertEqual((await self.ask("GET", path))[0], 401)
            self.assertEqual((await self.ask("GET", path, "x" * 43))[0], 401)
        self.assertEqual((await self.ask("POST", "/v1/link", account=None))[0], 400)

    async def test_access_is_checked_every_time(self):
        key = (await self.sign_in())[1]["key"]
        self.members[100] = []
        self.assertEqual((await self.ask("GET", "/v1/release?channel=beta", key))[0], 403)
        self.assertEqual((await self.ask("GET", "/v1/release/v1.0.0/bot.zip", key))[0], 403)
        self.bot.is_ready = lambda: False
        self.assertEqual((await self.ask("GET", "/v1/release?channel=beta", key))[0], 503)

    async def test_key_of_another_account(self):
        key = (await self.sign_in())[1]["key"]
        self.report.reset_mock()
        for _ in range(3):
            self.assertEqual((await self.ask("GET", "/v1/release?channel=beta", key, OTHER_ACCOUNT))[0], 401)
        self.assertEqual(self.report.call_count, 1)
        self.assertEqual((await self.ask("GET", "/v1/release?channel=beta", key))[0], 200)

    async def test_reset_and_removal(self):
        key, second = (await self.sign_in())[1]["key"], (await self.sign_in())[1]["key"]
        self.assertEqual((await self.ask("GET", "/v1/release?channel=beta", second))[0], 200)
        self.assertEqual(await self.manager.reset(self.citizen), 2)
        self.assertEqual((await self.ask("GET", "/v1/release?channel=beta", key))[0], 401)
        await self.sign_in()
        self.assertEqual(await self.manager.reset(), 1)
        await self.sign_in()
        await self.citizen.delete()
        self.assertEqual(await MacroKey.all().count(), 0)

    async def test_unused_key_expires(self):
        key = (await self.sign_in())[1]["key"]
        await MacroKey.all().update(last_used=datetime.now(UTC) - KEY_VALID - timedelta(minutes=1))
        self.assertEqual((await self.ask("GET", "/v1/release?channel=beta", key))[0], 401)
        self.assertEqual(await MacroKey.all().count(), 0)

    async def test_rate_limits(self):
        statuses = [(await self.ask("POST", "/v1/link"))[0] for _ in range(api.SIGN_INS_PER_MINUTE + 1)]
        self.assertEqual(statuses[-2:], [200, 429])
        other = {"CF-Connecting-IP": "203.0.113.9"}
        self.assertEqual((await self.ask("POST", "/v1/link", **other))[0], 200)
        for _ in range(api.REQUESTS_PER_MINUTE):
            status, _ = await self.ask("GET", "/nothing")
        self.assertEqual(status, 429)

    async def test_too_busy(self):
        self.manager.api._active = api.MAX_CONCURRENT
        self.assertEqual((await self.ask("GET", "/nothing"))[0], 503)


if __name__ == "__main__":
    unittest.main()
