import sqlite3
import unittest
from datetime import UTC, date, datetime, timedelta
from unittest import mock

import discord

from citizens import stats
from citizens.models import Citizen, CitizenActivity, CitizenCount, Citizenship
from citizens.period import Period, parse_period, recent_months
from citizens.ui import citizen_details
from citizens.ui.stats import citizen_stats_panel
from creative.models import Level
from farms.models import FarmCompletion
from farms.stats import player_farms
from libs.database import Database
from libs.exceptions import BadRequestException
from registration.models import Recruitment
from tests.helpers import temp_database, temp_db_path

NOW = datetime(2027, 1, 20, 12, tzinfo=UTC)
TODAY = NOW.date()
JANUARY = parse_period(None, None, None, TODAY)


async def add(name: str, joined: datetime = NOW, seen_after: float = 0, user_id: int | None = None,
              citizenship: Citizenship = Citizenship.CITIZEN) -> Citizen:
    citizen = await Citizen.create(in_game_name=name, citizenship=citizenship)
    # Past the signals, which would update Discord.
    await Citizen.filter(id=citizen.id).update(
        joined_at=joined, last_online=joined + timedelta(days=seen_after), user_id=user_id
    )
    return await Citizen.get(id=citizen.id)


class PeriodTest(unittest.TestCase):
    def days(self, *args) -> tuple[str, str]:
        period = parse_period(*args, TODAY)
        return str(period.first), str(period.last)

    def test_periods(self):
        self.assertEqual(self.days(None, None, None), ("2027-01-01", "2027-01-20"))
        self.assertEqual(self.days("2026-12", None, None), ("2026-12-01", "2026-12-31"))
        self.assertEqual(self.days("december 2026", None, None), ("2026-12-01", "2026-12-31"))
        self.assertEqual(self.days("2024-02", None, None), ("2024-02-01", "2024-02-29"))
        self.assertEqual(self.days(None, "2026-12-30", "2027-01-02"), ("2026-12-30", "2027-01-02"))
        self.assertEqual(self.days(None, "2027-01-05", None), ("2027-01-05", "2027-01-20"))
        self.assertEqual(self.days(None, "2027-01-05", "2027-03-01"), ("2027-01-05", "2027-01-20"))

    def test_errors(self):
        for args in (
            ("2026-12", "2026-12-01", None), (None, None, "2026-12-01"), (None, "2027-01-05", "2027-01-04"),
            ("2026-13", None, None), (None, "2027-02-30", None), ("2027-02", None, None), (None, "2027-01-21", None),
        ):
            with self.subTest(args), self.assertRaises(BadRequestException):
                parse_period(*args, TODAY)

    def test_recent_months(self):
        months = recent_months(TODAY)
        self.assertEqual((months[0], months[1], len(set(months))), (date(2027, 1, 1), date(2026, 12, 1), 12))


class StatsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await temp_database(self)

    async def test_counts(self):
        await add("A", citizenship=Citizenship.PRIMARY_CITIZEN)
        await add("B")
        self.assertIsNone((await stats.count_stats(JANUARY, TODAY)).changes)
        december = parse_period("2026-12", None, None, TODAY)
        self.assertIsNone(await stats.count_stats(december, TODAY))

        await CitizenCount.create(day=date(2027, 1, 3), primaries=0, azorians=3, residents=1)
        found = await stats.count_stats(JANUARY, TODAY)
        self.assertEqual(list(found.counts.values()), [1, 1, 0])
        self.assertEqual((list(found.changes.values()), found.since), ([1, -2, -1], date(2027, 1, 3)))

        await CitizenCount.create(day=date(2026, 12, 30), primaries=0, azorians=1, residents=0)
        found = await stats.count_stats(JANUARY, TODAY)
        self.assertEqual((list(found.changes.values()), found.since), ([1, 0, 0], None))
        self.assertEqual(list((await stats.count_stats(december, TODAY)).counts.values()), [0, 1, 0])

    async def test_record_counts_keeps_the_last_of_the_day(self):
        await stats.record_counts(TODAY)
        await add("A")
        await stats.record_counts(TODAY)
        self.assertEqual([record.azorians for record in await CitizenCount.all()], [1])

    async def test_activity(self):
        a, b = await add("A"), await add("B")
        for citizen, day in ((a, 1), (a, 2), (b, 2), (b, 8), (b, 9), (b, 10), (a, 10)):
            await CitizenActivity.create(citizen=citizen, day=date(2026, 12, day))
        period = Period(date(2026, 12, 1), date(2026, 12, 10), "")
        self.assertEqual(await stats.average_per_day(period, TODAY), 4 / 3)
        self.assertEqual(await stats.unique_seen(period), 2)
        self.assertEqual(await stats.unique_seen(Period(date(2026, 12, 1), date(2026, 12, 9), "")), 1)
        self.assertEqual(await stats.average_per_day(period, date(2026, 12, 10)), 1)  # today isn't over
        self.assertIsNone(await stats.average_per_day(period, date(2026, 12, 8)))
        self.assertEqual([(c.in_game_name, n) for c, n in await stats.most_active(period, 3)], [("B", 3), ("A", 1)])
        self.assertEqual(await stats.days_seen(a, date(2026, 12, 11), 3), [False, True, False])

    async def test_retention(self):
        old, recent = NOW - timedelta(days=14), NOW - timedelta(days=13)
        people = [(old, await add("A", old, 6.9)), (old, await add("B", old, 7)), (old, None)]
        result = stats.retention(people, NOW)
        self.assertEqual((result.text, result.note("x", "xs")), ("33%", None))
        result = stats.retention([*people, (recent, await add("C", recent, 8))], NOW)
        self.assertEqual(result.text, "33%\\*")
        self.assertIn("1 x is left out", result.note("x", "xs"))
        self.assertEqual(stats.retention([(recent, None)], NOW).text, "Too early to tell\\*")
        self.assertIsNone(stats.retention([], NOW).text)

    async def test_panel(self):
        a = await add("A_b", NOW - timedelta(days=15), 10, user_id=5)
        await add("New")
        await CitizenActivity.create(citizen=a, day=date(2027, 1, 6))
        await Recruitment.create(recruiter=a, recruit_name="New", recruited_at=int(NOW.timestamp()))
        for name in ("a_B", "a_B", "Un_known"):
            await FarmCompletion.create(player=name, farm_name="F", finished_at=int(NOW.timestamp()))
        embed = (await citizen_stats_panel(JANUARY, NOW))["embed"]
        self.assertEqual(embed.title, "Citizen Stats · January 2027")
        self.assertIn("1 different person", embed.description)
        for text in ("Members **2**", "0.1 people", "**New members:** 2", "100%\\*", "1 new member is left out"):
            self.assertIn(text, embed.description)
        self.assertEqual(
            [field.value for field in embed.fields],
            ["1. <@5>, 1 day", "1. <@5>, 1 recruit", "1. <@5>, 2 farms\n2. Un\\_known, 1 farm"],
        )
        farms = await player_farms("A_b", 0)
        self.assertEqual((farms.recent, farms.rank, farms.total), (2, 1, 2))
        old = (await citizen_stats_panel(parse_period("2026-11", None, None, TODAY), NOW))["embed"]
        self.assertIn("not recorded", old.description)

    async def test_recruiting_survives_rename_and_removal(self):
        recruiter = await add("R", user_id=5)
        joined = datetime.now(UTC) - timedelta(days=30)
        recruits = [await add("X", joined, 20), await add("Y", joined, 20)]
        for recruit in recruits:
            await Recruitment.create(
                recruiter=recruiter, recruit=recruit, recruit_name=recruit.in_game_name,
                recruited_at=int(joined.timestamp()),
            )
        await Citizen.filter(id=recruits[0].id).update(in_game_name="Renamed")
        await Citizen.filter(id=recruits[1].id).delete()
        self.assertIn("after a week: 50%", await citizen_details._recruiting(recruiter, datetime.now(UTC)))
        self.assertIn("Recruited by <@5>", await citizen_details._recruiting(recruits[0], datetime.now(UTC)))

    async def test_public_view_hides_access(self):
        citizen = await add("A", user_id=5)
        with mock.patch.object(citizen_details, "access_lines", mock.AsyncMock(return_value=["x"])):
            for public in (False, True):
                embed = discord.Embed()
                await citizen_details.add_details(mock.Mock(), embed, citizen, public=public)
                self.assertEqual("Access" in [field.name for field in embed.fields], not public)

    async def test_who_sees_access(self):
        citizen = await add("A", user_id=5)
        for viewer, citizen_mod, level, macros_mod, expected in (
            (5, False, Level.REMOVED, False, ["Creative", "Macros"]),
            (6, True, Level.REMOVED, False, ["Creative", "Macros"]),
            (6, False, Level.MODERATOR, False, ["Creative"]),
            (6, False, Level.BUILDER, True, ["Macros"]),
            (6, False, Level.BUILDER, False, []),
        ):
            with (
                mock.patch.object(citizen_details, "is_citizen_mod", mock.AsyncMock(return_value=citizen_mod)),
                mock.patch.object(citizen_details, "is_macros_mod", return_value=macros_mod),
                mock.patch.object(citizen_details.creative, "level_of_user", mock.AsyncMock(return_value=level)),
                mock.patch.object(citizen_details, "_creative", mock.AsyncMock(return_value="x")),
                mock.patch.object(citizen_details, "_macros", mock.AsyncMock(return_value="x")),
            ):
                interaction = mock.Mock()
                interaction.user.id = viewer
                lines = await citizen_details.access_lines(interaction, citizen)
                self.assertEqual([line.split(":")[0] for line in lines], expected)


class MigrationTest(unittest.IsolatedAsyncioTestCase):
    async def test_links_old_recruitments(self):
        path = temp_db_path(self)
        db = Database(path)
        await db.connect()
        recruiter, recruit = await add("R"), await add("New_Guy")
        await db.close()

        # Back to how the table was before.
        old = sqlite3.connect(path)
        old.executescript(
            f"""
            DROP TABLE recruitments;
            CREATE TABLE recruitments (
                id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, recruit_name VARCHAR(255) NOT NULL,
                recruited_at BIGINT NOT NULL, recruiter_id INT NOT NULL REFERENCES citizens (id) ON DELETE CASCADE
            );
            INSERT INTO recruitments (recruit_name, recruited_at, recruiter_id)
            VALUES ('new_guy', 1, {recruiter.id}), ('Gone', 1, {recruiter.id});
            PRAGMA user_version = 5;
            """
        )
        old.close()

        db = Database(path)
        await db.connect()
        self.addAsyncCleanup(db.close)
        links = await Recruitment.all().order_by("id").values_list("recruit_id", flat=True)
        self.assertEqual(links, [recruit.id, None])
        await Citizen.filter(id=recruit.id).delete()
        self.assertEqual(await Recruitment.filter(recruit_id=None).count(), 2)
