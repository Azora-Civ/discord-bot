import os

os.environ.setdefault("DISCORD_TOKEN", "test")
os.environ.setdefault("GUILD_ID", "1")

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tortoise.connection import get_connection

from farms.listeners import farm_update
from farms.listeners.farm_update import farm_events, handle_farm_event
from farms.models import Farm, FarmCompletion
from farms.stats import ranked_completions
from libs.database import MIGRATIONS, Database, _migration_plain_farmer_names
from libs.general_settings import KIRA_USER

BULK = "\n".join([
    "`[23:27:58]` `[AzoraFarms]` **[borito185]** finished: Badlands Oak L7",
    "`[23:28:01]` `[AzoraFarms]` **[Steve]** hello",
    "`[23:28:02]` `[AzoraFarms]` **[Steve]** started: Savanna Oak L2",
    "`[23:28:03]` `[AzoraFarms]` **[Alex]** finished: Savanna Melon",
])


class FarmEventsTest(unittest.TestCase):
    def test_single(self):
        self.assertEqual(
            farm_events("`[23:27:58]` `[AzoraFarms]` **[borito185]** started: Badlands Oak L7"),
            [("started", "Badlands Oak L7", "borito185")],
        )
        self.assertEqual(farm_events("`[23:27:58]` `[AzoraFarms]` **[borito185]** hello"), [])

    def test_bulk(self):
        self.assertEqual(farm_events(BULK), [
            ("finished", "Badlands Oak L7", "borito185"),
            ("started", "Savanna Oak L2", "Steve"),
            ("finished", "Savanna Melon", "Alex"),
        ])

    def test_name_and_event_must_share_a_line(self):
        self.assertEqual(farm_events("**[Steve]** hello\nstarted: Savanna Melon"), [])


class PlainNamesTest(unittest.IsolatedAsyncioTestCase):
    def test_backslash_is_removed(self):
        self.assertEqual(
            farm_events(r"`[19:49:35]` `[AzoraFarms]` **[IamConI\_I]** started: Savanna Oak L2"),
            [("started", "Savanna Oak L2", "IamConI_I")],
        )

    async def test_migration(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        path = str(Path(folder.name) / "test.db")
        db = Database(path)
        await db.connect()
        place = {"posxyz": "0 0 0", "regrow_time": 1, "farm_time": 1}
        old = {"last_farmed_by": r"IamConI\_I", "info": r"keep \ this", "requirements": None}
        await Farm.create(name="Old", additional_data=old, **place)
        await Farm.create(name="Never farmed", **place)
        for player in (r"IamConI\_I", "IamConI_I", "Steve"):
            await FarmCompletion.create(player=player, farm_name="Old", finished_at=1)
        # as it was before this migration
        await get_connection("default").execute_script(
            f"PRAGMA user_version = {MIGRATIONS.index(_migration_plain_farmer_names)};"
        )
        await db.close()

        db = Database(path)
        await db.connect()
        self.addAsyncCleanup(db.close)
        self.assertEqual((await Farm.get(name="Old")).additional_data, old | {"last_farmed_by": "IamConI_I"})
        self.assertEqual((await Farm.get(name="Never farmed")).additional_data, {})
        self.assertEqual(await ranked_completions(0), [("IamConI_I", 2), ("Steve", 1)])


class HandleFarmEventTest(unittest.IsolatedAsyncioTestCase):
    async def test_bulk(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        db = Database(str(Path(folder.name) / "test.db"))
        await db.connect()
        self.addAsyncCleanup(db.close)
        for name in ("Badlands Oak L7", "Savanna Oak L2", "Savanna Melon"):
            await Farm.create(name=name, posxyz="0 0 0", regrow_time=1, farm_time=1)

        message = SimpleNamespace(author=SimpleNamespace(id=KIRA_USER.value), content=BULK)
        with (
            mock.patch.object(farm_update, "announce_milestone", mock.AsyncMock()) as milestone,
            mock.patch.object(farm_update.FARM_LEADERBOARD, "refresh_live_safely", mock.AsyncMock()) as refresh,
        ):
            await handle_farm_event(message)

        self.assertEqual(await FarmCompletion.all().order_by("id").values_list("player", "farm_name"), [
            ("borito185", "Badlands Oak L7"), ("Alex", "Savanna Melon"),
        ])
        started = await Farm.get(name="Savanna Oak L2")
        self.assertIsNotNone(started.started_time)
        self.assertIsNone(started.finished_time)
        self.assertEqual(started.last_user, "Steve")
        self.assertEqual(milestone.await_count, 2)
        refresh.assert_awaited_once()
