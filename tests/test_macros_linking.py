import unittest

from macros.access import has_any_role
from macros.linking import CODE_ALPHABET, VALID_SECONDS, PendingLinks, chat_command, codes_in

ACCOUNT = "069a79f4-44e9-4726-a5be-fca90e38aaf5"
LINE = "`[23:27:58]` `[AzoraFarms]` **[borito185]** link: K7P2QX"


def codes(content: str) -> list[tuple[str, str]]:
    return list(codes_in(content, "AzoraFarms"))


class KiraLinesTest(unittest.TestCase):
    def test_plain(self):
        self.assertEqual(codes(LINE), [("borito185", "K7P2QX")])

    def test_escaped_name(self):
        self.assertEqual(codes(r"`[19:49:35]` `[AzoraFarms]` **[IamConI\_I]** link: K7P2QX"), [("IamConI_I", "K7P2QX")])

    def test_bulk(self):
        content = "\n".join([
            "`[23:27:58]` `[AzoraFarms]` **[borito185]** started: Badlands Oak L7",
            LINE,
            "`[23:27:59]` `[AzoraFarms]` **[Steve]** link: ABCDEF",
        ])
        self.assertEqual(codes(content), [("borito185", "K7P2QX"), ("Steve", "ABCDEF")])

    def test_other_group(self):
        self.assertEqual(codes(LINE.replace("AzoraFarms", "Evil")), [])

    def test_fakes(self):
        for fake in (
            # typed by a player in chat
            f"`[23:27:58]` `[AzoraFarms]` **[Mallory]** {LINE}",
            "`[23:27:58]` `[AzoraFarms]` **[Mallory]** hi **[borito185]** link: K7P2QX",
            "`[23:27:58]` `[Evil]` **[Mallory]** `[AzoraFarms]` **[borito185]** link: K7P2QX",
            # a snitch named like a sign-in
            f"`[23:27:58]` `[AzoraFarms]` **Mallory** is at {LINE}",
            LINE + " hello",
            LINE.lower(),
        ):
            self.assertEqual(codes(fake), [], fake)


class PendingLinksTest(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.links = PendingLinks(clock=lambda: self.now)

    def test_collected_once(self):
        ticket, code = self.links.create(ACCOUNT)
        self.assertFalse(self.links.check(ticket).claimed)
        self.links.unclaimed(code).citizen_id = 5
        self.assertEqual(self.links.check(ticket).citizen_id, 5)
        self.assertIsNone(self.links.check(ticket))

    def test_code_works_once(self):
        _, code = self.links.create(ACCOUNT)
        self.links.unclaimed(code).refusal = "no"
        self.assertIsNone(self.links.unclaimed(code))

    def test_expires(self):
        ticket, code = self.links.create(ACCOUNT)
        self.now = VALID_SECONDS
        self.assertIsNone(self.links.unclaimed(code))
        self.assertIsNone(self.links.check(ticket))

    def test_code_is_not_the_ticket(self):
        _, code = self.links.create(ACCOUNT)
        self.assertIsNone(self.links.check(code))

    def test_forget(self):
        tickets = [self.links.create(ACCOUNT) for _ in range(2)]
        for citizen_id, (_, code) in enumerate(tickets):
            self.links.unclaimed(code).citizen_id = citizen_id
        self.links.forget(0)
        self.assertIsNone(self.links.check(tickets[0][0]))
        self.assertIsNotNone(self.links.check(tickets[1][0]))

    def test_said_code_is_recognised(self):
        _, code = self.links.create(ACCOUNT)
        said = chat_command("AzoraFarms", code).removeprefix("/g AzoraFarms ")
        self.assertEqual(codes(f"`[1:02:03]` `[AzoraFarms]` **[Steve]** {said}"), [("Steve", code)])
        self.assertFalse(set("01OI") & set(CODE_ALPHABET))


class RolesTest(unittest.TestCase):
    def test_roles(self):
        self.assertTrue(has_any_role([1, 2], (2, 3)))
        self.assertFalse(has_any_role([1], (2, 3)))
        self.assertFalse(has_any_role([1], None))  # not configured: nobody
