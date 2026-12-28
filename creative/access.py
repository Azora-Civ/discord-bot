"""Decides who has which level on the creative server, and keeps the server in line with it."""

import asyncio
import logging
from dataclasses import dataclass, field

import discord

import globals
from citizens.models import Citizen
from config import CREATIVE_LINK_HOST, CREATIVE_LINK_PORT, CREATIVE_LINK_TOKEN
from creative.link import ChangeFailed, CreativeLink, Player, Snapshot
from creative.models import CreativeAccess, Level
from creative.mojang import Account, LookupFailed, find_accounts
from creative.rules import desired_level, reconcile
from creative.settings import LEVEL_ROLES
from creative.ui.names import player_name
from libs.discord_utils.formatting import citizen_label, citizen_mention, discord_mention
from libs.key_value import KeyValue
from libs.log_channel import AUTOMATIC, lines_or_more, report

log = logging.getLogger(__name__)

SYNC_INTERVAL_SECONDS = 5 * 60
SYNC_DELAY_SECONDS = 2  # lets a burst of changes collect into one sync
SNAPSHOT_KEY = "creative.last_snapshot"


@dataclass
class RoleProblems:
    """People whose role gives access, but whose Minecraft account is unknown."""

    without_citizen: list[int] = field(default_factory=list)  # user ids
    without_account: list[Citizen] = field(default_factory=list)


class AccessManager:
    def __init__(self) -> None:
        self.link = CreativeLink(CREATIVE_LINK_TOKEN, CREATIVE_LINK_HOST, CREATIVE_LINK_PORT, self.request_sync)
        self.role_problems = RoleProblems()
        self.last_snapshot: Snapshot | None = None  # also known while the server is offline
        self._lock = asyncio.Lock()
        self._wakeup = asyncio.Event()
        self._loop_task: asyncio.Task | None = None
        # Names Mojang did not know, so they are not looked up on every sync. Cleared on restart.
        self._unknown_names: set[str] = set()
        self._warned_empty = False
        self._logged_problems: set[str] = set()

    # ===== Lifecycle =====
    async def start(self) -> None:
        stored = await KeyValue.get_json(SNAPSHOT_KEY)
        if stored:
            self.last_snapshot = Snapshot.parse(stored)
        await self.link.start()
        self._loop_task = asyncio.create_task(self._sync_loop(), name="creative-sync")

    async def stop(self) -> None:
        if self._loop_task is not None:
            self._loop_task.cancel()
            await asyncio.gather(self._loop_task, return_exceptions=True)
            self._loop_task = None
        await self.link.stop()

    def request_sync(self) -> None:
        self._wakeup.set()

    async def _sync_loop(self) -> None:
        await globals.bot.wait_until_ready()
        while True:
            try:
                await asyncio.wait_for(self._wakeup.wait(), SYNC_INTERVAL_SECONDS)
                await asyncio.sleep(SYNC_DELAY_SECONDS)
            except TimeoutError:
                pass
            self._wakeup.clear()
            try:
                await self.sync()
            except Exception:  # keep the loop alive; it retries next time
                log.exception("Creative access sync failed")

    # ===== Levels =====
    def level_from_roles(self, member: discord.Member | None) -> Level:
        if member is None:
            return Level.REMOVED
        role_ids = {role.id for role in member.roles}
        return max(
            (level for level, setting in LEVEL_ROLES.items() if role_ids.intersection(setting.value or ())),
            default=Level.REMOVED,
        )

    def role_level(self, access: CreativeAccess) -> Level:
        """The level from roles. `access.citizen` must be loaded."""
        if access.citizen is None or access.citizen.user_id is None:
            return Level.REMOVED
        return self.level_from_roles(_guild().get_member(access.citizen.user_id))

    def level(self, access: CreativeAccess) -> Level:
        return desired_level(access.direct, self.role_level(access))

    async def level_of_user(self, user: discord.abc.User) -> Level:
        """What a Discord user may do with the /creative commands."""
        if not isinstance(user, discord.Member):
            return Level.REMOVED
        if user.guild_permissions.administrator:
            return Level.ADMIN
        return await self.creative_level(user)

    async def creative_level(self, user: discord.Member) -> Level:
        """The level a Discord user has on the server."""
        access = await CreativeAccess.filter(citizen__user_id=user.id).prefetch_related("citizen").first()
        return desired_level(access.direct if access else None, self.level_from_roles(user))

    # ===== Accounts =====
    async def find(self, name: str | None = None, citizen: Citizen | None = None) -> CreativeAccess | None:
        """Find someone's entry, or an unsaved new one if Mojang knows the name. May raise LookupFailed."""
        if citizen is None and name is not None:
            citizen = await Citizen.find_by_name(name)
        if citizen is not None:
            access = await CreativeAccess.filter(citizen_id=citizen.id).prefetch_related("citizen").first()
            name = citizen.in_game_name
        else:
            access = await CreativeAccess.filter(name__iexact=name).prefetch_related("citizen").first()
        if access is not None:
            return access

        account = (await find_accounts([name])).get(name.casefold())
        if account is None:
            return None
        return await self._entry(account, citizen)

    async def _entry(self, account: Account, citizen: Citizen | None) -> CreativeAccess:
        access = await CreativeAccess.filter(uuid=account.uuid).prefetch_related("citizen").first()
        if access is None:
            access = CreativeAccess(uuid=account.uuid, name=account.name)
            access.citizen = None
        if citizen is not None:
            access.citizen = citizen
            access.citizen_name = citizen.in_game_name
        return access

    # ===== Changes =====
    async def set_direct(self, access: CreativeAccess, direct: Level | None) -> bool:
        """Set or clear a direct level. Returns whether the server has it now; may raise ChangeFailed."""
        async with self._lock:
            access.direct = direct
            await access.save()
            if not self.link.connected:
                return False
            await self._apply(access, self.level(access))
            return True

    async def _apply(self, access: CreativeAccess, level: Level) -> None:
        await self.link.set_level(access.uuid, access.name, level)
        access.applied = level
        await access.save(update_fields=["applied"])

        # The snapshot was made before this change, and comparing with it would look like an in-game change.
        snapshot = self.link.snapshot
        if snapshot is None:
            return
        if level == Level.REMOVED:
            snapshot.players.pop(access.uuid, None)
        else:
            snapshot.players[access.uuid] = Player(access.uuid, access.name, level)

    # ===== Sync =====
    async def sync(self) -> None:
        async with self._lock:
            guild = _guild()
            if not guild.chunked:
                await guild.chunk()
            if not guild.chunked:
                # Members that are not loaded would seem to have no roles, and lose their access.
                log.warning("The member list is not loaded; skipping the creative access sync")
                return

            await self._link_citizens(guild)
            self._log_problems()

            snapshot = self.link.snapshot
            if not self.link.connected or snapshot is None:
                return
            self.last_snapshot = snapshot
            await KeyValue.set_json(SNAPSHOT_KEY, snapshot.to_json())
            await self._sync_server(snapshot)

    def _log_problems(self) -> None:
        """Log what keeps people from getting access, once per problem."""
        problems = {f"{discord_mention(user_id)} has a creative role, but is not a citizen"
                    for user_id in self.role_problems.without_citizen}
        problems |= {f"{citizen_label(citizen)} has a creative role, but no Minecraft account is called "
                     f"`{citizen.in_game_name}`"
                     for citizen in self.role_problems.without_account}
        if self.link.connected:
            snapshot = self.link.snapshot
            problems.update(snapshot.problems)
            if not snapshot.whitelist_enabled:
                problems.add("The creative server's whitelist is off, so everyone can join")
            if not snapshot.online_mode:
                problems.add("The creative server is in offline mode, so it can't recognise accounts")
        for problem in sorted(problems - self._logged_problems):
            log.warning(problem)
        self._logged_problems = problems

    async def _link_citizens(self, guild: discord.Guild) -> None:
        """Find the Minecraft accounts of citizens who are on the server or have a role that gives access."""
        citizens = await Citizen.all()
        by_user = {citizen.user_id: citizen for citizen in citizens if citizen.user_id is not None}
        by_name = {citizen.in_game_name.casefold(): citizen for citizen in citizens}
        entries = await CreativeAccess.all().prefetch_related("citizen")
        problems = RoleProblems()

        # Forget accounts found under a name that was edited since; it is looked up again below.
        for access in entries:
            if access.citizen is not None and access.citizen.in_game_name != access.citizen_name:
                await _set_citizen(access, None)
        linked_ids = {access.citizen.id for access in entries if access.citizen is not None}

        for access in entries:
            citizen = by_name.get(access.name.casefold())
            if access.citizen is None and citizen is not None and citizen.id not in linked_ids:
                await _set_citizen(access, citizen)
                linked_ids.add(citizen.id)

        missing = []
        for member in guild.members:
            if member.bot or self.level_from_roles(member) == Level.REMOVED:
                continue
            citizen = by_user.get(member.id)
            if citizen is None:
                problems.without_citizen.append(member.id)
            elif citizen.id not in linked_ids:
                missing.append(citizen)

        to_look_up = [c.in_game_name for c in missing if c.in_game_name.casefold() not in self._unknown_names]
        try:
            accounts = await find_accounts(to_look_up) if to_look_up else {}
            self._unknown_names.update(
                name.casefold() for name in to_look_up if name.casefold() not in accounts
            )
        except LookupFailed as error:
            log.warning("%s; trying again later", error)
            accounts = {}
        for citizen in missing:
            account = accounts.get(citizen.in_game_name.casefold())
            if account is None:
                problems.without_account.append(citizen)
            else:
                await (await self._entry(account, citizen)).save()
        self.role_problems = problems

    async def _sync_server(self, snapshot: Snapshot) -> None:
        if not snapshot.levels_known:
            log.warning("The creative server has no LuckPerms; not changing anything")
            return
        entries = {access.uuid: access for access in await CreativeAccess.all().prefetch_related("citizen")}
        if not snapshot.players and any(access.applied for access in entries.values()):
            if not self._warned_empty:
                log.warning("The creative server suddenly has nobody whitelisted; not changing anything")
            self._warned_empty = True
            return
        self._warned_empty = False

        kept, changed = [], []
        for player in list(snapshot.players.values()):
            if player.uuid not in entries:
                access = CreativeAccess(
                    uuid=player.uuid, name=player.name or player.uuid, direct=player.level, applied=player.level
                )
                access.citizen = None
                await access.save()
                name = discord.utils.escape_markdown(await citizen_mention(access.name))
                kept.append(f"{name}: {player.level.display_name}")
                self.request_sync()  # links it to a citizen, if there is one

        for access in entries.values():
            player = snapshot.players.get(access.uuid)
            observed = player.level if player else Level.REMOVED
            if player and player.name and player.name != access.name:  # they changed their name
                access.name = player.name
                await access.save(update_fields=["name"])
            before = access.applied or Level.REMOVED
            decision = reconcile(access.direct, self.role_level(access), access.applied, observed)

            if decision.send is not None:
                try:
                    await self._apply(access, decision.send)
                except ChangeFailed as error:
                    log.warning("Could not make %s %s on the creative server: %s",
                                player_name(access), decision.send.display_name, error)
                    if not self.link.connected:
                        return
                    continue
                changed.append(f"{player_name(access)}: {before.display_name} → {decision.send.display_name}")
            elif access.direct != decision.direct or access.applied != observed:
                if access.direct != decision.direct:
                    kept.append(f"{player_name(access)}: {observed.display_name}")
                access.direct = decision.direct
                access.applied = observed
                await access.save(update_fields=["direct", "applied"])

        if kept:
            report("Creative access set in-game", lines_or_more(kept), colour=AUTOMATIC)
        if changed:
            report("Creative access updated", lines_or_more(changed), colour=AUTOMATIC)


async def _set_citizen(access: CreativeAccess, citizen: Citizen | None) -> None:
    access.citizen = citizen
    access.citizen_name = citizen.in_game_name if citizen else None
    await access.save(update_fields=["citizen_id", "citizen_name"])


def _guild() -> discord.Guild:
    # globals.guild starts as a REST-only guild; the gateway one has the member and role caches.
    return globals.bot.get_guild(globals.guild.id) or globals.guild


manager = AccessManager()
