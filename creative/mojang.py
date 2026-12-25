import logging
from collections.abc import Iterable
from typing import NamedTuple
from uuid import UUID

import aiohttp

log = logging.getLogger(__name__)

URL = "https://api.minecraftservices.com/minecraft/profile/lookup/bulk/byname"
NAMES_PER_REQUEST = 10  # Mojang's limit


class Account(NamedTuple):
    uuid: str
    name: str


class LookupFailed(Exception):
    """Mojang could not be reached, so nothing is known about the names."""


async def find_accounts(names: Iterable[str]) -> dict[str, Account]:
    """Find the Minecraft accounts that have these names now, by casefolded name. Unknown names are left out."""
    names = [name for name in names if is_valid_name(name)]
    accounts = {}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
            for start in range(0, len(names), NAMES_PER_REQUEST):
                async with session.post(URL, json=names[start:start + NAMES_PER_REQUEST]) as response:
                    response.raise_for_status()
                    for profile in await response.json():
                        account = Account(str(UUID(profile["id"])), profile["name"])
                        accounts[account.name.casefold()] = account
    except (aiohttp.ClientError, TimeoutError) as error:
        raise LookupFailed(f"Mojang lookup failed: {error!r}") from error
    return accounts


def is_valid_name(name: str) -> bool:
    return 2 <= len(name) <= 16 and name.isascii() and name.replace("_", "a").isalnum()
