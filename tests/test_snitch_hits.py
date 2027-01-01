import os

os.environ.setdefault("DISCORD_TOKEN", "test")
os.environ.setdefault("GUILD_ID", "1")

import unittest
from types import SimpleNamespace
from unittest import mock

from citizens import cog
from citizens.cog import CitizensCog
from libs.general_settings import KIRA_USER
from libs.kira import snitch_hits
from registration.listeners import snitch_hit

BULK = "\n".join([
    "`[1:00:00]` `[Azora]` **Steve** is at Gate (1,2,3)",
    r"`[1:00:01]` `[Azora]` **IamConI\_I** is at Gate (1,2,3)",
    "`[1:00:02]` `[Azora]` **Steve** is at Market (4,5,6)",
    "`[1:00:03]` `[Azora]` **Alex** logged out at Gate (1,2,3)",
])


def kira(content):
    return SimpleNamespace(author=SimpleNamespace(id=KIRA_USER.value), content=content)


class SnitchHitsTest(unittest.IsolatedAsyncioTestCase):
    def test_everyone_once(self):
        self.assertEqual(snitch_hits(BULK), ["Steve", "IamConI_I"])
        self.assertEqual(snitch_hits(BULK.splitlines()[0]), ["Steve"])
        self.assertEqual(snitch_hits("hello"), [])

    async def test_one_failure_does_not_stop_the_rest(self):
        recorded = []

        async def find(in_game_name):
            return in_game_name

        async def record(name):
            if name == "Steve":
                raise RuntimeError
            recorded.append(name)

        with (
            mock.patch.object(cog.Citizen, "get_or_none", find),
            mock.patch.object(cog, "record_activity", record),
            self.assertLogs(cog.log, "ERROR"),
        ):
            await CitizensCog.on_message(SimpleNamespace(), kira(BULK))
        self.assertEqual(recorded, ["IamConI_I"])

    async def test_registration_accepts_any_snitch(self):
        content = BULK + "\n`[1:00:04]` `[Other group]` **Bob** is at Some farm (7,8,9)"
        with mock.patch.object(snitch_hit, "hit_registration_snitch", mock.AsyncMock()) as hit:
            await snitch_hit.handle_registration_snitch(kira(content))
        self.assertEqual([call.args[0] for call in hit.await_args_list], ["Steve", "IamConI_I", "Bob"])

    async def test_registration_is_saved_once(self):
        registration = SimpleNamespace(snitch_hit=False, save=mock.AsyncMock())
        with mock.patch.object(snitch_hit.Registration, "get_or_none", mock.AsyncMock(return_value=registration)):
            await snitch_hit.hit_registration_snitch("Steve")
            await snitch_hit.hit_registration_snitch("Steve")
        self.assertTrue(registration.snitch_hit)
        registration.save.assert_awaited_once()
