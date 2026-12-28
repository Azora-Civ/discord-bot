import itertools
import sqlite3
import time
import unittest
from unittest import mock

import discord

from libs.database import Database
from libs.exceptions import BadRequestException
from taskboards import refresh
from taskboards.actions import add_task, can_mark_done, mark_tasks
from taskboards.autocomplete import managed_board_from_option, task_autocomplete, task_from_option
from taskboards.helpers import format_tasks, one_off_spec, parse_tasks
from taskboards.models import BoardTask, TaskBoard, TaskState
from taskboards.ui.appearance_modal import AppearanceModal
from taskboards.ui.board_panel import board_message
from taskboards.ui.configure_modal import ConfigureBoardModal, sync_tasks
from taskboards.ui.manage_panel import manage_panel
from tests.helpers import temp_database, temp_db_path

DAY = 24 * 60 * 60
CHANNEL = 5
USER = mock.Mock(id=7, mention="<@7>")


class ParseTest(unittest.TestCase):
    def test_formats(self):
        specs = parse_tasks("Rails | 7d\nGate | now | 1d\nTrees | 3d | 12h\nSign | | 0")
        self.assertEqual(
            [(spec.name, spec.interval, spec.delete_after) for spec in specs],
            [("Rails", 7 * DAY, None), ("Gate", 0, DAY), ("Trees", 3 * DAY, DAY // 2), ("Sign", 0, 0)],
        )

    def test_errors(self):
        for text in ("Rails", "Rails |", "| 7d", "Rails | now", "Gate | now |", "Gate | x | 1d", "a | 1d | 1d | 1d"):
            with self.subTest(text), self.assertRaises(BadRequestException):
                parse_tasks(text)


class BoardTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await temp_database(self)
        for target, replacement in (
            ("taskboards.ui.board_panel.globals", mock.Mock()),
            ("taskboards.ui.configure_modal.globals", mock.Mock()),
            ("taskboards.refresh.globals", mock.Mock()),
            ("taskboards.actions.report", mock.Mock()),
            ("taskboards.autocomplete.can_mark_done", lambda interaction, board: board.title != "Secret"),
        ):
            patcher = mock.patch(target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.board = await TaskBoard.create(title="Board", channel_id=CHANNEL, alert_channel_id=9)

    async def sync(self, text: str, opened: set[str] = frozenset(), board: TaskBoard | None = None) -> list[str]:
        return await sync_tasks(board or self.board, parse_tasks(text), opened)

    async def task(self, name: str) -> BoardTask:
        return await BoardTask.get(name=name)

    async def rewind(self, seconds: int) -> None:
        """Pretend that time has passed."""
        for task in await BoardTask.all():
            task.added_at -= seconds
            if task.last_done_at is not None:
                task.last_done_at -= seconds
            await task.save()

    async def alerts(self) -> list[str]:
        with mock.patch("taskboards.refresh.send_to_updates_channel", mock.AsyncMock(return_value=True)) as send:
            await refresh.tick()
        return [call.kwargs["content"] for call in send.await_args_list]

    async def test_start_state(self):
        await self.sync("Rails | 7d")
        self.board.start_done = True
        await self.sync("Rails | 7d\nFurnace | 1d\nGate | now | 1d")
        self.assertEqual((await self.task("Rails")).state(), TaskState.DUE)
        self.assertEqual((await self.task("Furnace")).state(), TaskState.DONE)
        self.assertEqual((await self.task("Gate")).state(), TaskState.DUE)
        self.assertEqual(await self.alerts(), [])
        await self.rewind(DAY)
        self.assertIn("**Furnace** is due again", (await self.alerts())[0])

    async def test_one_off_waits_pings_and_is_deleted(self):
        await self.sync("Trees | 3d | 1d")
        self.assertEqual((await self.task("Trees")).state(), TaskState.WAITING)
        self.assertEqual(await self.alerts(), [])
        await self.rewind(3 * DAY)
        self.assertIn("**Trees** is due on", (await self.alerts())[0])
        self.assertEqual(await self.alerts(), [])

        await mark_tasks(self.board, [await self.task("Trees")], TaskState.DONE, USER)
        embed = (await board_message(self.board))["embed"]
        self.assertIn("~~Trees~~", embed.fields[-1].value)
        self.assertIn("<@7>", embed.fields[-1].value)
        self.assertEqual(await self.alerts(), [])
        self.assertTrue(await BoardTask.exists(name="Trees"))
        await self.rewind(DAY)
        await self.alerts()
        self.assertFalse(await BoardTask.exists(name="Trees"))

    async def test_kept_zero_is_deleted_at_once(self):
        await self.sync("Gate | now | 0")
        await mark_tasks(self.board, [await self.task("Gate")], TaskState.DONE, USER)
        self.assertEqual(await BoardTask.all().count(), 0)

    async def test_configure_round_trip_and_completed(self):
        text = "Rails | 1w\nGate | now | 1d\nTrees | 3d | 0"
        await self.sync(text)
        self.assertEqual(format_tasks(await self.board.ordered_tasks()), text)
        self.assertEqual(await self.sync(text), [])

        await mark_tasks(self.board, [await self.task("Gate")], TaskState.DONE, USER)
        modal = ConfigureBoardModal(self.board, await self.board.ordered_tasks())
        self.assertNotIn("Gate", modal.tasks_input.default)
        # Completed while the modal was open: not added again, and still shown as completed.
        self.assertEqual(await self.sync(text, {"gate", "trees"}), [])
        self.assertTrue((await self.task("Gate")).completed)
        # Added again on purpose; then the completed one can't be reopened.
        self.assertEqual(len(await self.sync(text)), 1)
        done = await BoardTask.get(name="Gate", last_done_at__isnull=False)
        with self.assertRaises(BadRequestException):
            await mark_tasks(self.board, [done], TaskState.DUE, USER)

    async def test_change_kind_and_interval(self):
        await self.sync("Rails | 7d")
        self.assertEqual(len(await self.sync("Rails | 1d | 1d")), 2)
        self.assertEqual((await self.task("Rails")).state(), TaskState.WAITING)
        await self.rewind(DAY)
        self.assertEqual(len(await self.alerts()), 1)
        await self.sync("Rails | 2d | 1d")
        await self.rewind(DAY)
        self.assertEqual(len(await self.alerts()), 1)

    async def test_mark_due(self):
        await self.sync("Trees | 3d | 1d")
        for state in (TaskState.DUE, TaskState.DONE, TaskState.DUE):
            await mark_tasks(self.board, [await self.task("Trees")], state, USER)
            self.assertEqual((await self.task("Trees")).state(), state)
        self.assertEqual(await self.alerts(), [])

    async def test_suggestions(self):
        boards = [
            await TaskBoard.create(title=title, channel_id=channel)
            for title, channel in (("Farm", CHANNEL), ("Else", 6), ("Secret", CHANNEL), ("Farm", CHANNEL))
        ]
        await self.sync("Rails | 7d\nTrees | 3d | 1d\nGate | now | 1d")
        await self.sync("rails | 7d", board=boards[0])
        await self.sync("Away | 7d", board=boards[1])
        await self.sync("Hidden | 7d", board=boards[2])
        interaction = mock.Mock(channel_id=CHANNEL)

        found = await task_autocomplete(interaction, "")
        self.assertEqual([choice.name for choice in found], ["Rails (Board)", "Gate", "rails (Farm)", "Trees"])
        self.assertEqual([choice.name for choice in await task_autocomplete(interaction, "far")], ["rails (Farm)"])
        self.assertEqual((await task_from_option(interaction, found[2].value)).board, boards[0])
        self.assertEqual((await task_from_option(interaction, "GATE")).name, "Gate")
        for bad in ("Rails", "Away", "Hidden"):
            with self.subTest(bad), self.assertRaises(BadRequestException):
                await task_from_option(interaction, bad)

        await self.sync("Rails | 7d", board=boards[3])
        names = [choice.name for choice in await task_autocomplete(interaction, "(#")]
        self.assertEqual(len(names), 2)

    async def test_add(self):
        await self.sync("Rails | 7d")
        await add_task(self.board, one_off_spec(" Fix  gate ", "now", "1d"), USER)
        self.assertEqual(format_tasks(await self.board.ordered_tasks()), "Rails | 1w\nFix gate | now | 1d")
        with self.assertRaises(BadRequestException):
            await add_task(self.board, one_off_spec("fix gate", "3d", "1d"), USER)
        for name, wait in (("a | b", "now"), ("", "now"), ("a", "soon")):
            with self.assertRaises(BadRequestException):
                one_off_spec(name, wait, "1d")
        # Added while the configure modal was open, which listed only Rails: it stays, and Rails goes.
        await self.sync("New | 1d", {"rails"})
        self.assertEqual({task.name for task in await BoardTask.all()}, {"Fix gate", "New"})

    async def test_add_board_choice(self):
        interaction = mock.Mock(channel_id=CHANNEL)
        with mock.patch("taskboards.autocomplete.can_manage", lambda interaction, board: board.title != "Secret"):
            await TaskBoard.create(title="Secret", channel_id=CHANNEL)
            self.assertEqual(await managed_board_from_option(interaction, None), self.board)
            with self.assertRaises(BadRequestException):
                await managed_board_from_option(interaction, "Secret")
            farm = await TaskBoard.create(title="Farm", channel_id=CHANNEL)
            with self.assertRaises(BadRequestException):
                await managed_board_from_option(interaction, None)
            self.assertEqual(await managed_board_from_option(interaction, str(farm.id)), farm)

    async def test_everyone_can_mark(self):
        await self.sync("Rails | 7d")
        with mock.patch("taskboards.actions.can_manage", return_value=False):
            self.assertFalse(can_mark_done(mock.Mock(), self.board))
            self.board.open_marking = True
            self.assertTrue(can_mark_done(mock.Mock(), self.board))
        view = (await manage_panel(self.board, manager=False))["view"]
        labels = [item.label for item in view.children if isinstance(item, discord.ui.Button)]
        self.assertEqual(labels, ["Mark done"])

    async def test_discord_limits(self):
        lines = "\n".join(f"{i:02} {'x' * 97} | 1d" for i in range(25))
        await self.sync(lines)
        for i in range(30):
            await BoardTask.create(
                board=self.board, name=f"{i:02} {'y' * 97}", interval=0, delete_after=DAY,
                last_done_at=int(time.time()), last_done_by=7,
            )
        for compact in (False, True):
            self.board.compact = compact
            embed = (await board_message(self.board))["embed"]
            self.assertLessEqual(len(embed.fields), 25)
            self.assertLessEqual(len(embed.description), 4096)
        view = (await manage_panel(self.board))["view"]
        self.assertEqual(len(view.task_select.options), 25)

        modals = (ConfigureBoardModal(self.board, []), AppearanceModal(self.board))
        for modal in modals:
            self.assertLessEqual(len(modal.children), 5)
            for label in modal.children:
                self.assertLessEqual(len(label.text), 45)
                self.assertLessEqual(len(label.description or ""), 100)
                self.assertLessEqual(len(getattr(label.component, "placeholder", None) or ""), 100)
            modal.to_dict()


def snowflake(age: float) -> int:
    return discord.utils.time_snowflake(discord.utils.utcnow()) - (int(age * 1000) << 22)


class FakeChannel(discord.abc.Messageable):
    """Holds messages, oldest first."""

    def __init__(self):
        self.id = CHANNEL
        self.messages = []
        self.counter = itertools.count()
        self.forbidden = False

    async def _get_channel(self):
        return self

    @property
    def last_message_id(self) -> int:
        return self.messages[-1].id

    def add(self, age: float, type=discord.MessageType.default, pinned=False, reference=None):
        message_id = snowflake(age) + next(self.counter)
        message = mock.Mock(id=message_id, type=type, pinned=pinned, channel=self, reference=reference)

        async def delete():
            self.messages.remove(message)

        async def pin():
            message.pinned = True
            self.add(-0.01, discord.MessageType.pins_add, reference=mock.Mock(message_id=message.id))

        message.delete, message.pin, message.edit = delete, pin, mock.AsyncMock()
        self.messages.append(message)
        return message

    async def send(self, **message):
        if self.forbidden:
            raise discord.Forbidden(mock.Mock(status=403, reason=""), "")
        return self.add(0)

    async def history(self, limit, after=None):
        found = [m for m in self.messages if after is None or m.id > after.id]
        for message in found[:limit] if after else found[::-1][:limit]:
            yield message


class RepostTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await temp_database(self)
        self.channel = FakeChannel()

        async def get_message(channel_id, message_id):
            return next((m for m in self.channel.messages if m.id == message_id), None)

        for target, replacement in (
            ("taskboards.ui.board_panel.globals", mock.Mock()),
            ("taskboards.refresh.get_channel", mock.AsyncMock(return_value=self.channel)),
            ("taskboards.refresh.get_message", get_message),
        ):
            patcher = mock.patch(target, replacement)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.board = await self.add_board(5000)

    async def add_board(self, age: float, pinned=False) -> TaskBoard:
        message = self.channel.add(age, pinned=pinned)
        return await TaskBoard.create(title="Board", channel_id=CHANNEL, message_id=message.id, repost_after=1800)

    async def moved(self) -> bool:
        before = [message.id for message in self.channel.messages]
        await refresh.tick()
        return [message.id for message in self.channel.messages] != before

    async def test_waits_for_quiet(self):
        self.assertFalse(await self.moved())
        self.channel.add(3000)
        self.channel.add(60)
        self.assertFalse(await self.moved())
        self.channel.messages.pop()
        self.assertTrue(await self.moved())
        self.assertEqual(self.channel.last_message_id, (await TaskBoard.get()).message_id)
        self.assertEqual(len(self.channel.messages), 2)
        self.assertFalse(await self.moved())

    async def test_off_by_default(self):
        await TaskBoard.all().update(repost_after=None)
        self.channel.add(3000)
        self.assertFalse(await self.moved())

    async def test_two_boards_do_not_take_turns(self):
        await self.add_board(4000)
        self.assertFalse(await self.moved())
        self.channel.add(3000)
        self.assertTrue(await self.moved())
        for message, board in zip(self.channel.messages[-2:], await TaskBoard.all(), strict=True):
            self.assertEqual(message.id, board.message_id)
        with mock.patch("taskboards.refresh._age", return_value=3000):
            self.assertFalse(await self.moved())

    async def test_stays_pinned(self):
        self.channel.messages[0].pinned = True
        self.channel.add(3000)
        self.assertTrue(await self.moved())
        self.assertTrue(self.channel.messages[-1].pinned)
        self.assertEqual(self.channel.last_message_id, (await TaskBoard.get()).message_id)
        self.channel.add(2000, discord.MessageType.pins_add)
        with mock.patch("taskboards.refresh._age", return_value=3000):
            self.assertFalse(await self.moved())

    async def test_stale_board_follows_the_repost(self):
        stale = await TaskBoard.get()
        self.channel.add(3000)
        await self.moved()
        await refresh.refresh_board(stale)
        self.assertEqual(stale.message_id, self.channel.last_message_id)
        self.assertEqual((await TaskBoard.get()).message_id, self.channel.last_message_id)

    async def test_forbidden_turns_it_off(self):
        self.channel.add(3000)
        self.channel.forbidden = True
        with self.assertLogs("taskboards.refresh", "WARNING"):
            self.assertFalse(await self.moved())
        self.assertIsNone((await TaskBoard.get()).repost_after)


class MigrationTest(unittest.IsolatedAsyncioTestCase):
    async def test_old_board_keeps_its_tasks(self):
        path = temp_db_path(self)
        db = Database(path)
        await db.connect()
        board = await TaskBoard.create(title="Old", channel_id=1)
        await BoardTask.create(board=board, name="Rails", interval=DAY)
        await db.close()

        old = sqlite3.connect(path)
        old.executescript(
            "ALTER TABLE task_boards DROP COLUMN start_done; ALTER TABLE task_boards DROP COLUMN open_marking;"
            "ALTER TABLE task_boards DROP COLUMN repost_after; ALTER TABLE task_board_tasks DROP COLUMN delete_after;"
            "ALTER TABLE task_board_tasks DROP COLUMN added_at; PRAGMA user_version = 6;"
        )
        old.close()

        db = Database(path)
        await db.connect()
        self.addAsyncCleanup(db.close)
        self.assertFalse((await TaskBoard.get()).start_done)
        task = await BoardTask.get()
        self.assertFalse(task.one_off)
        self.assertEqual(task.state(), TaskState.DUE)
