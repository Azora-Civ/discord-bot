import os

os.environ.setdefault("DISCORD_TOKEN", "test")
os.environ.setdefault("GUILD_ID", "1")

import unittest
from types import SimpleNamespace
from unittest import mock

import discord

from farms.listeners import replace_mention as listener
from libs.general_settings import KIRA_USER


def line(name, text):
    return f"`[23:27:58]` `[AzoraFarms]` **[{name}]** {text}"


class ReplaceMentionTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.users = {
            user_id: SimpleNamespace(id=user_id, mention=f"<@{user_id}>", send=mock.AsyncMock()) for user_id in (1, 2)
        }
        citizens = {"Steve": SimpleNamespace(user_id=1), "Alex_1": SimpleNamespace(user_id=2)}
        for name, fake in (
            ("Citizen", SimpleNamespace(find_by_name=mock.AsyncMock(side_effect=citizens.get))),
            ("get_user", mock.AsyncMock(side_effect=self.users.get)),
        ):
            patch = mock.patch.object(listener, name, fake)
            patch.start()
            self.addCleanup(patch.stop)

    async def relay(self, *lines):
        """Returns what was sent in the channel, or None."""
        message = SimpleNamespace(
            author=SimpleNamespace(id=KIRA_USER.value),
            content="\n".join(lines),
            channel=SimpleNamespace(send=mock.AsyncMock()),
            delete=mock.AsyncMock(),
        )
        await listener.replace_mention(message)
        self.deleted = message.delete.await_count == 1
        sent = message.channel.send.await_args_list
        self.assertLessEqual(len(sent), 1)
        return sent[0].args[0] if sent else None

    async def test_no_ping(self):
        self.assertIsNone(await self.relay(line("Steve", "hello")))
        self.assertFalse(self.deleted)

    async def test_single(self):
        self.assertEqual(await self.relay(line("Steve", "<@!> help")), line("Steve", "<@1> help"))
        self.assertTrue(self.deleted)

    async def test_each_line_pings_its_own_player(self):
        self.assertEqual(
            await self.relay(line("Bob", "hello"), line("Steve", "<@!> help"), line(r"Alex\_1", "<@!> stuck")),
            "\n".join([line("Bob", "hello"), line("Steve", "<@1> help"), line(r"Alex\_1", "<@2> stuck")]),
        )

    async def test_only_private_lines_go_to_the_player(self):
        failure = discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "DMs are closed")
        self.users[1].send.side_effect = failure
        with self.assertLogs(listener.log, "ERROR"):
            sent = await self.relay(line("Bob", "hello"), line("Steve", "<@!p> a"), line(r"Alex\_1", "<@!p> b"))
        self.assertEqual(sent, line("Bob", "hello"))
        self.users[2].send.assert_awaited_once_with(line(r"Alex\_1", "<@2> b"))

    async def test_unknown_player(self):
        self.assertIsNone(await self.relay(line("Bob", "<@!> help")))
        self.assertEqual(await self.relay(line("Bob", "<@!> help"), line("Steve", "hello")), line("Steve", "hello"))
