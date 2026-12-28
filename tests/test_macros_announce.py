import unittest
from unittest import mock

from macros import announce
from macros.announce import announce_new, readable_notes, release_embed
from macros.mirror import Release
from tests.helpers import temp_database

NOTES = """# [2.3.0-beta.1](https://github.com/Azora-Civ/macros/compare/v2.2.2...v2.3.0-beta.1) (2026-12-23)


### Bug Fixes

* crafting, placing and logout fixes ([5608ced](https://github.com/Azora-Civ/macros/commit/5608ced076ebc2dae39b0b6d)), \
closes [#12](https://github.com/Azora-Civ/macros/issues/12)


### Features

* /bot build crop_layer (a layer) ([0bc6af2](https://github.com/Azora-Civ/macros/commit/0bc6af29b14f13cd))
"""


def release(version: str) -> Release:
    return Release(version, "-" in version, 1, "0" * 64, NOTES)


class NotesTest(unittest.TestCase):
    def test_links_and_heading_are_left_out(self):
        self.assertEqual(
            readable_notes(NOTES),
            "### Bug Fixes\n* crafting, placing and logout fixes, closes #12\n\n"
            "### Features\n* /bot build crop_layer (a layer)",
        )

    def test_handwritten(self):
        self.assertEqual(readable_notes("Hello\r\n\r\n[Guide](https://example.com)"), "Hello\n\n[Guide](https://example.com)")

    def test_embed_fits(self):
        self.assertEqual(len(release_embed(Release("v1.0.0", False, 1, "", "a" * 9000)).description), 4096)
        self.assertEqual(release_embed(Release("v1.0.0", False, 1, "")).description, "No description.")


class AnnounceTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        await temp_database(self)
        self.bot = mock.Mock()
        self.channel = mock.Mock(value=5)
        self.send = mock.AsyncMock(return_value=True)
        for target, name, new in (
            (announce.globals, "bot", self.bot),
            (announce, "UPDATES_CHANNEL", self.channel),
            (announce, "send_to_updates_channel", self.send),
        ):
            patch = mock.patch.object(target, name, new, create=True)
            patch.start()
            self.addCleanup(patch.stop)

    async def announced(self, *versions: str) -> list[str]:
        """What is posted when these are the releases, newest first."""
        self.send.reset_mock()
        await announce_new([release(version) for version in versions])
        return [call.kwargs["embed"].title.removeprefix("Macros ") for call in self.send.call_args_list]

    async def test_each_new_release_once(self):
        self.assertEqual(await self.announced("v2.3.0-beta.1", "v2.2.2", "v2.2.1"), [])
        self.assertEqual(await self.announced("v2.3.0-beta.1", "v2.2.2", "v2.2.1"), [])
        self.assertEqual(
            await self.announced("v2.3.0-beta.3", "v2.3.0-beta.2", "v2.2.2"), ["v2.3.0-beta.2", "v2.3.0-beta.3"]
        )
        self.assertEqual(await self.announced("v2.3.0-beta.3", "v2.2.3", "v2.2.2"), ["v2.2.3"])
        self.assertEqual(await self.announced("v2.3.0", "v2.3.0-beta.3", "v2.2.3"), ["v2.3.0"])
        self.assertEqual(await self.announced("v2.3.0-beta.3", "v2.2.3"), [])  # v2.3.0 was deleted

    async def test_waits_until_ready(self):
        await self.announced("v1.0.0")
        self.bot.is_ready.return_value = False
        self.assertEqual(await self.announced("v1.1.0", "v1.0.0"), [])
        self.bot.is_ready.return_value = True
        self.assertEqual(await self.announced("v1.1.0", "v1.0.0"), ["v1.1.0"])

    async def test_nothing_old_when_the_channel_is_set_later(self):
        self.channel.value = None
        await self.announced("v1.0.0")
        self.assertEqual(await self.announced("v1.1.0", "v1.0.0"), [])
        self.channel.value = 5
        self.assertEqual(await self.announced("v1.1.0", "v1.0.0"), [])
