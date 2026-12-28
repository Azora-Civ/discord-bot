"""Signing in: run.js gets a code and a secret ticket, says the code in a CivMC group, and Kira relays that to Discord.

CivMC vouches for the name in front of the message, so that tells which citizen holds the ticket.
"""

import hashlib
import re
import secrets
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from libs.kira import plain_name

VALID_SECONDS = 120
MAX_PENDING = 200
CODE_LENGTH = 6
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # without lookalikes

# One whole line of a relayed message. Kira writes everything before "link:", so a player can't fake another's name:
# `[23:27:58]` `[AzoraFarms]` **[IamConI\_I]** link: K7P2QX
LINE_REGEX = re.compile(
    r"`\[\d{1,2}:\d{2}:\d{2}\]` `\[([^`\[\]]+)\]` \*\*\[((?:\\?\w){1,16})\]\*\* "
    rf"link: ([{CODE_ALPHABET}]{{{CODE_LENGTH}}})",
    re.ASCII,
)


class TooManyPending(Exception):
    pass


@dataclass
class Pending:
    code: str
    account: str
    expires: float
    citizen_id: int | None = None  # set once approved
    refusal: str | None = None  # why it was refused

    @property
    def claimed(self) -> bool:
        return self.citizen_id is not None or self.refusal is not None


def hash_secret(secret: str) -> str:
    """Enough for long random secrets; a slow password hash is only needed for guessable ones."""
    return hashlib.sha256(secret.encode()).hexdigest()


def chat_command(group: str, code: str) -> str:
    """What run.js says. It only accepts a /g command with plain characters."""
    return f"/g {group} link: {code}"


def codes_in(content: str, group: str) -> Iterator[tuple[str, str]]:
    """The (in-game name, code) of each sign-in in a message by Kira, which may hold several lines."""
    for line in content.splitlines():
        match = LINE_REGEX.fullmatch(line.strip())
        if match and match.group(1).casefold() == group.casefold():
            yield plain_name(match.group(2)), match.group(3)


class PendingLinks:
    """Sign-ins that are waiting for their code. Kept in memory: after a restart, people just try again."""

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._clock = clock
        self._by_ticket: dict[str, Pending] = {}  # by hash of the ticket

    def create(self, account: str) -> tuple[str, str]:
        """Returns the (ticket, code)."""
        self._drop_expired()
        if len(self._by_ticket) >= MAX_PENDING:
            raise TooManyPending
        used = {pending.code for pending in self._by_ticket.values()}
        while (code := "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))) in used:
            pass
        ticket = secrets.token_urlsafe(32)
        self._by_ticket[hash_secret(ticket)] = Pending(code, account, self._clock() + VALID_SECONDS)
        return ticket, code

    def unclaimed(self, code: str) -> Pending | None:
        """The sign-in with this code, if nobody said the code before."""
        self._drop_expired()
        return next((p for p in self._by_ticket.values() if p.code == code and not p.claimed), None)

    def check(self, ticket: str) -> Pending | None:
        """The sign-in of this ticket. Once claimed, its result can be collected once."""
        self._drop_expired()
        key = hash_secret(ticket)
        pending = self._by_ticket.get(key)
        if pending is not None and pending.claimed:
            del self._by_ticket[key]
        return pending

    def forget(self, citizen_id: int | None = None) -> None:
        """Drop the approved sign-ins of a citizen, or everything."""
        if citizen_id is None:
            self._by_ticket.clear()
            return
        self._by_ticket = {
            key: pending for key, pending in self._by_ticket.items() if pending.citizen_id != citizen_id
        }

    def _drop_expired(self) -> None:
        now = self._clock()
        self._by_ticket = {key: pending for key, pending in self._by_ticket.items() if pending.expires > now}
