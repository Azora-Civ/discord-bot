"""The rules for who gets which level. Pure functions, tested in tests/test_creative_rules.py."""

from typing import NamedTuple

from creative.models import Level


def desired_level(direct: Level | None, from_roles: Level) -> Level:
    return from_roles if direct is None else direct


class Decision(NamedTuple):
    direct: Level | None  # the new direct level
    send: Level | None  # what the server must change to, if anything


def reconcile(direct: Level | None, from_roles: Level, applied: Level | None, observed: Level) -> Decision:
    """Compare what the bot wants with what the server has.

    `applied` is the last level the server confirmed, so it tells who made a change: if the server no longer has
    it, someone changed it in-game. That is kept as a direct level, unless Discord changed too; then Discord wins.
    """
    if applied is None:
        # First time the server is seen: keep the access people already have.
        if direct is None and observed != Level.REMOVED:
            return Decision(observed, None)
        applied = Level.REMOVED if direct is None else None

    desired = desired_level(direct, from_roles)
    if desired == observed:
        return Decision(direct, None)
    if desired == applied:
        return Decision(observed, None)
    return Decision(direct, desired)


def may_set(actor: Level, mods_can_set: bool, current: Level, new: Level) -> bool:
    """Whether someone may move another person from one level to another."""
    if actor == Level.ADMIN:
        return True
    return actor == Level.MODERATOR and mods_can_set and current < Level.MODERATOR and new < Level.MODERATOR
