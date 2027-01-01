import unittest
from unittest import mock

import discord

import globals
from citizens.models import Citizen, Citizenship
from libs import log_channel
from registration.commands.decisions import _accept_registration
from registration.helpers import forget_registration_of_deleted_thread
from registration.listeners import registration_changed
from registration.models import Registration
from registration.ui.citizen_application_modal import _report_edit
from registration.ui.recruiter_select_panel import select_recruiter
from tests.helpers import temp_database


class RegistrationReportsTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await temp_database(self)
        guild = mock.Mock()
        guild.get_member.return_value = None
        guild.fetch_member = mock.AsyncMock(side_effect=discord.NotFound(mock.Mock(status=404), "unknown"))
        for patch in (
            mock.patch.object(globals, "guild", guild, create=True),
            mock.patch.object(registration_changed, "update_registration_message", mock.AsyncMock()),
            mock.patch("registration.commands.decisions.RECRUITING_LEADERBOARD", mock.AsyncMock()),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        log_channel._pending.clear()
        self.addCleanup(log_channel._pending.clear)
        self.mod = mock.Mock(mention="<@1>")
        self.recruiter = await Citizen.create(in_game_name="Rec", user_id=3, citizenship=Citizenship.CITIZEN)
        self.registration = await Registration.create(
            poster_id=2, is_for_self=True, in_game_name="New_Guy", data={"thread_id": 9}
        )

    def reports(self) -> list[tuple[str, str]]:
        found = [(embed.title, embed.description) for embed in log_channel._pending]
        log_channel._pending.clear()
        return found

    async def test_recruiter_then_forced_approval(self):
        for _ in range(2):  # choosing the same one again is no change
            await select_recruiter(self.registration, self.recruiter, self.mod)
        self.assertEqual(
            self.reports(), [("Registration recruiter set", "<@2> (`New_Guy`): *none* → <@3>\n-# By <@1>")]
        )
        await _accept_registration(self.registration, True, self.mod)
        self.assertEqual(self.reports(), [(
            "Registration approved",
            "<@2> (`New_Guy`) is now a citizen as **Azorian**, in <#9>.\nRecruited by <@3>.\n"
            "⚠️ Forced: the applicant was not seen on a snitch.\n-# By <@1>",
        )])
        self.assertFalse(await Registration.exists())

    async def test_closed_is_reported_once(self):
        for _ in range(2):
            await forget_registration_of_deleted_thread(self.registration)
        self.assertEqual(
            self.reports(), [("Registration closed", "<@2> (`New_Guy`): its thread was deleted before a decision.")]
        )

    async def test_edit(self):
        after = await Registration.get(id=self.registration.id)
        _report_edit(mock.Mock(user=self.mod), self.registration, after)
        self.assertEqual(self.reports(), [])
        after.in_game_name, after.citizenship_type = "Other", Citizenship.RESIDENT
        _report_edit(mock.Mock(user=self.mod), self.registration, after)
        self.assertEqual(self.reports(), [(
            "Registration edited",
            "<@2> (`Other`)\nIn-game name: `New_Guy` → `Other`\nCitizenship: Azorian → **Resident**\n-# By <@1>",
        )])
