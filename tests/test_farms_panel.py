import os

os.environ.setdefault("DISCORD_TOKEN", "test")
os.environ.setdefault("GUILD_ID", "1")

import unittest
from unittest import mock

from farms.formatting import format_state_short
from farms.models import Farm, FarmState
from farms.settings import COMPACT_PANEL
from farms.ui.all_farms_panel import all_farms_panel
from libs import settings
from tests.helpers import temp_database

NOW = 1_800_000_000
HOUR = 3600


@mock.patch("time.time", return_value=NOW)
class ShortStateTest(unittest.TestCase):
    def test_time_left(self, _):
        for seconds, expected in (
            (0, "1m"), (20, "1m"), (HOUR // 2, "30m"), (HOUR // 2 + 1, "31m"), (59 * 60, "59m"),
            (59 * 60 + 1, "1h"), (HOUR, "1h"), (int(13.4 * HOUR), "13h"), (int(13.5 * HOUR), "14h"),
        ):
            with self.subTest(seconds=seconds):
                self.assertEqual(format_state_short(FarmState.GROWING, NOW + seconds), expected)

    def test_other_states(self, _):
        self.assertEqual(format_state_short(FarmState.FULLY_GROWN, NOW - 1), "✅")
        self.assertEqual(format_state_short(FarmState.BEING_FARMED, NOW + 1), "⚒️")
        self.assertEqual(format_state_short(FarmState.UNKNOWN, None), "❓")


class PanelTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await temp_database(self)
        patcher = mock.patch("time.time", return_value=NOW)
        patcher.start()
        self.addCleanup(patcher.stop)

    async def add(self, name: str, ready_in: int) -> None:
        await Farm.create(name=name, posxyz="0 0 0", regrow_time=HOUR, farm_time=1, finished_time=NOW + ready_in - HOUR)

    async def fields(self, compact: bool) -> list[tuple[str, str]]:
        with mock.patch.dict(settings._values, {COMPACT_PANEL.key: compact}):
            embed = (await all_farms_panel())["embed"]
        return [(field.name, field.value) for field in embed.fields]

    async def test_compact(self):
        await self.add("Savanna Oak L10", 14 * HOUR)
        await self.add("Savanna Oak L2", 32 * 60)
        await self.add("savanna oak L1", -5)
        await self.add("Savanna Melon", -5)
        await self.add("DF Dark Oak L1", -5)
        await self.add("Bleeze", -5)
        self.assertEqual(await self.fields(compact=True), [
            ("DF", "**Dark Oak:** ✅"),
            ("Savanna", "**Melon:** ✅\n**Oak:** ✅ 32m 14h"),
            ("Other", "**Bleeze:** ✅"),
        ])

    async def test_off_keeps_the_old_layout(self):
        await self.add("Savanna Oak L1", -5)
        await self.add("Savanna Oak L2", -5)
        self.assertFalse(COMPACT_PANEL.default)
        self.assertEqual(await self.fields(compact=False), [("Savanna Oak", "L1-L2: ✅ Ready")])
