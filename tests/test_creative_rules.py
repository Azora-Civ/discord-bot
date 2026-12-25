"""Run with: python -m unittest discover tests"""

import unittest

from creative.models import Level
from creative.rules import Decision, desired_level, may_set, reconcile

REMOVED, SPECTATOR, BUILDER, MODERATOR, ADMIN = Level


class DesiredLevelTest(unittest.TestCase):
    def test_direct_beats_roles_both_ways(self):
        self.assertEqual(desired_level(SPECTATOR, ADMIN), SPECTATOR)
        self.assertEqual(desired_level(REMOVED, BUILDER), REMOVED)
        self.assertEqual(desired_level(None, BUILDER), BUILDER)


class ReconcileTest(unittest.TestCase):
    def test_first_connection_keeps_existing_access(self):
        self.assertEqual(reconcile(None, BUILDER, None, SPECTATOR), Decision(SPECTATOR, None))
        self.assertEqual(reconcile(None, REMOVED, None, ADMIN), Decision(ADMIN, None))

    def test_first_connection_adds_people_with_a_role(self):
        self.assertEqual(reconcile(None, BUILDER, None, REMOVED), Decision(None, BUILDER))

    def test_first_connection_applies_direct_levels(self):
        self.assertEqual(reconcile(BUILDER, REMOVED, None, SPECTATOR), Decision(BUILDER, BUILDER))
        self.assertEqual(reconcile(REMOVED, BUILDER, None, SPECTATOR), Decision(REMOVED, REMOVED))

    def test_nothing_to_do(self):
        self.assertEqual(reconcile(None, BUILDER, BUILDER, BUILDER), Decision(None, None))

    def test_role_changes_are_sent(self):
        self.assertEqual(reconcile(None, BUILDER, SPECTATOR, SPECTATOR), Decision(None, BUILDER))
        self.assertEqual(reconcile(None, REMOVED, BUILDER, BUILDER), Decision(None, REMOVED))

    def test_in_game_changes_become_direct(self):
        self.assertEqual(reconcile(None, SPECTATOR, SPECTATOR, ADMIN), Decision(ADMIN, None))
        self.assertEqual(reconcile(BUILDER, REMOVED, BUILDER, REMOVED), Decision(REMOVED, None))

    def test_discord_wins_if_both_changed(self):
        self.assertEqual(reconcile(MODERATOR, REMOVED, SPECTATOR, BUILDER), Decision(MODERATOR, MODERATOR))

    def test_both_changed_to_the_same(self):
        self.assertEqual(reconcile(None, BUILDER, SPECTATOR, BUILDER), Decision(None, None))


class MaySetTest(unittest.TestCase):
    def test_admins_may_do_everything(self):
        self.assertTrue(may_set(ADMIN, False, ADMIN, REMOVED))
        self.assertTrue(may_set(ADMIN, False, REMOVED, ADMIN))

    def test_moderators_stay_below_their_own_level(self):
        self.assertTrue(may_set(MODERATOR, True, REMOVED, BUILDER))
        self.assertTrue(may_set(MODERATOR, True, BUILDER, REMOVED))
        self.assertFalse(may_set(MODERATOR, True, BUILDER, MODERATOR))
        self.assertFalse(may_set(MODERATOR, True, MODERATOR, REMOVED))
        self.assertFalse(may_set(MODERATOR, True, ADMIN, SPECTATOR))

    def test_toggle(self):
        self.assertFalse(may_set(MODERATOR, False, REMOVED, SPECTATOR))

    def test_others_may_not(self):
        self.assertFalse(may_set(BUILDER, True, REMOVED, SPECTATOR))


if __name__ == "__main__":
    unittest.main()
