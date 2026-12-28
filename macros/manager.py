"""Ties the macros feature together: signing in, keys, the mirror of the releases, and the API."""

import asyncio
import logging
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import discord

import globals
from citizens.models import Citizen
from config import DB_PATH, GUILD_ID, MACROS_API_HOST, MACROS_API_PORT, MACROS_GITHUB_TOKEN
from libs.discord_utils.formatting import utc_based
from libs.discord_utils.users import is_kira
from libs.log_channel import AUTOMATIC, WARNING, report
from macros import access
from macros.api import MacrosApi
from macros.linking import Pending, PendingLinks, chat_command, codes_in, hash_secret
from macros.mirror import Mirror
from macros.models import MacroKey
from macros.settings import API_ENABLED, SIGN_IN_GROUP, USER_ROLES

log = logging.getLogger(__name__)

KEY_VALID = timedelta(days=30)  # without use
SAVE_USE_EVERY = timedelta(minutes=5)


class MacrosManager:
    def __init__(self) -> None:
        self.links = PendingLinks()
        self.mirror = Mirror(MACROS_GITHUB_TOKEN, Path(DB_PATH).resolve().parent / "macros_cache")
        self.api = MacrosApi(self, MACROS_API_HOST, MACROS_API_PORT)
        self._lock = asyncio.Lock()  # one start or stop of the API at a time
        self._started = False
        self._tasks: set[asyncio.Task] = set()
        self._reported_accounts: set[tuple[int, str]] = set()

    @property
    def enabled(self) -> bool:
        return bool(MACROS_GITHUB_TOKEN)

    # ===== Lifecycle =====
    async def start(self) -> None:
        if not self.enabled:
            log.info("MACROS_GITHUB_TOKEN is not set; the macros API is off")
            return
        self._started = True
        self.mirror.start()
        await self._apply_setting()

    async def stop(self) -> None:
        self._started = False
        await self._apply_setting()
        await self.mirror.stop()

    def setting_changed(self) -> None:
        task = asyncio.create_task(self._apply_setting(), name="macros-api-setting")
        self._tasks.add(task)  # asyncio itself does not keep a reference
        task.add_done_callback(self._tasks.discard)

    async def _apply_setting(self) -> None:
        async with self._lock:
            if self._started and API_ENABLED.value:
                await self.api.start()
            else:
                await self.api.stop()

    # ===== Signing in =====
    def start_link(self, account: str) -> tuple[str, str]:
        """Returns the ticket, and what to say in chat."""
        ticket, code = self.links.create(account)
        return ticket, chat_command(SIGN_IN_GROUP.value, code)

    async def handle_message(self, message: discord.Message) -> None:
        if not is_kira(message.author) or message.guild is None or message.guild.id != GUILD_ID:
            return
        for name, code in codes_in(message.content, SIGN_IN_GROUP.value):
            pending = self.links.unclaimed(code)
            if pending is not None:
                await self._claim(pending, name)

    async def _claim(self, pending: Pending, name: str) -> None:
        citizen = await access.find_citizen(name)
        try:
            refusal = await access.refusal(citizen)
        except access.Unavailable:
            refusal = "Azora's bot can't check your access right now. Try again in a minute."
        if pending.claimed:  # by someone else meanwhile
            return
        if refusal is None:
            pending.citizen_id = citizen.id
        else:
            pending.refusal = refusal
            log.info("Refused a macros sign-in by %s: %s", name, refusal)

    async def create_key(self, pending: Pending) -> str:
        key = secrets.token_urlsafe(32)
        citizen = await Citizen.get(id=pending.citizen_id)
        await MacroKey.create(citizen=citizen, key_hash=hash_secret(key), account=pending.account)
        report("Macros sign-in", f"{describe(citizen)} signed in on a new Minecraft instance.", colour=AUTOMATIC)
        return key

    # ===== Keys =====
    async def refusal(self, citizen: Citizen) -> str | None:
        return await access.refusal(citizen)

    async def use_key(self, secret: str, account: str, version: str | None) -> MacroKey | None:
        """The key with this secret, if it is valid for this Minecraft account."""
        key = await MacroKey.get_or_none(key_hash=hash_secret(secret)).prefetch_related("citizen")
        if key is None:
            return None
        now = datetime.now(UTC)
        if now - utc_based(key.last_used) > KEY_VALID:
            await key.delete()
            return None
        if key.account != account:
            self._report_wrong_account(key, account)
            return None
        if now - utc_based(key.last_used) > SAVE_USE_EVERY or (version is not None and version != key.version):
            key.last_used = now
            key.version = version or key.version
            await key.save(update_fields=["last_used", "version"])
        return key

    def _report_wrong_account(self, key: MacroKey, account: str) -> None:
        if (key.id, account) in self._reported_accounts or len(self._reported_accounts) >= 1000:
            return
        self._reported_accounts.add((key.id, account))
        report(
            "Macros key used by another account",
            f"The key of {describe(key.citizen)} was refused for Minecraft account `{account}`. They may have shared "
            "their files. `/macros reset` cancels their keys.",
            colour=WARNING,
        )

    async def reset(self, citizen: Citizen | None = None) -> int:
        """Cancel the keys of a citizen, or everyone's. Returns how many there were."""
        self.links.forget(citizen.id if citizen else None)
        keys = MacroKey.filter(citizen=citizen) if citizen else MacroKey.all()
        return await keys.delete()

    async def delete_expired(self) -> None:
        await MacroKey.filter(last_used__lt=datetime.now(UTC) - KEY_VALID).delete()


def describe(citizen: Citizen) -> str:
    name = f"`{citizen.in_game_name}`"
    return f"{name} (<@{citizen.user_id}>)" if citizen.user_id else name


def people_with_role() -> int:
    """How many server members have a role that can use the macros."""
    return sum(
        access.has_any_role((role.id for role in member.roles), USER_ROLES.value) for member in globals.guild.members
    )


manager = MacrosManager()
