"""Citizenship changes driven by snitch activity.

- Azorian -> Primary Azorian: active on CITIZENSHIP_PROMOTION_ACTIVE_DAYS days within the last
  CITIZENSHIP_PROMOTION_WINDOW_DAYS days.
- Primary Azorian -> Azorian: offline for CITIZENSHIP_PRIMARY_INACTIVE_DAYS.
- Azorian -> Resident: offline for CITIZENSHIP_CITIZEN_INACTIVE_DAYS.
Residents are never changed automatically, and a lock (see Citizen.lock_active) pauses all of this.
"""

import logging
from datetime import UTC, datetime, timedelta

from tortoise.functions import Count

import config as cfg
from citizens.models import Citizen, CitizenActivity, Citizenship
from libs.discord_utils.formatting import utc_based

log = logging.getLogger(__name__)


def decayed_citizenship(
    citizenship: Citizenship,
    last_online: datetime,
    active_days: int,
    now: datetime,
) -> Citizenship:
    """The citizenship the rules call for. Demotions cascade, so a long absence can drop two levels."""
    offline = now - utc_based(last_online)

    if citizenship == Citizenship.PRIMARY_CITIZEN and offline >= timedelta(days=cfg.CITIZENSHIP_PRIMARY_INACTIVE_DAYS):
        citizenship = Citizenship.CITIZEN

    if citizenship == Citizenship.CITIZEN:
        if offline >= timedelta(days=cfg.CITIZENSHIP_CITIZEN_INACTIVE_DAYS):
            return Citizenship.RESIDENT
        if active_days >= cfg.CITIZENSHIP_PROMOTION_ACTIVE_DAYS:
            return Citizenship.PRIMARY_CITIZEN

    return citizenship


async def active_day_counts(now: datetime, citizen_id: int | None = None) -> dict[int, int]:
    """Active days per citizen id within the promotion window (today included)."""
    first_day = (now - timedelta(days=cfg.CITIZENSHIP_PROMOTION_WINDOW_DAYS - 1)).date()
    query = CitizenActivity.filter(day__gte=first_day)
    if citizen_id is not None:
        query = query.filter(citizen_id=citizen_id)

    rows = await query.annotate(count=Count("id")).group_by("citizen_id").values("citizen_id", "count")
    return {row["citizen_id"]: row["count"] for row in rows}


async def apply_decay(citizen: Citizen, active_days: int, now: datetime) -> Citizenship | None:
    """Update one citizen. Returns the new citizenship if it changed."""
    if citizen.lock_active(now):
        return None

    expired_lock = citizen.citizenship_locked
    if expired_lock:
        citizen.set_lock(None, locked=False)

    old = citizen.citizenship
    new = decayed_citizenship(old, citizen.last_online, active_days, now)

    if new == old:
        if expired_lock:
            await citizen.save(update_fields=["citizenship_locked", "citizenship_locked_until"])
        return None

    citizen.citizenship = new
    await citizen.save(update_fields=["citizenship", "citizenship_locked", "citizenship_locked_until"])
    log.info("Citizenship of %s changed by decay: %s -> %s", citizen.in_game_name, old, new)
    return new


async def run_decay(now: datetime | None = None) -> int:
    """Apply decay to every citizen. Returns how many changed."""
    now = now or datetime.now(UTC)
    counts = await active_day_counts(now)

    changed = 0
    for citizen in await Citizen.exclude(citizenship=Citizenship.RESIDENT):
        try:
            if await apply_decay(citizen, counts.get(citizen.id, 0), now):
                changed += 1
        except Exception:
            log.exception("Failed to apply citizenship decay to %s", citizen.in_game_name)
    return changed


async def record_activity(citizen: Citizen, now: datetime | None = None) -> None:
    """Mark a citizen as seen now, and promote them right away if that earns it."""
    now = now or datetime.now(UTC)

    citizen.last_online = now
    await citizen.save(update_fields=["last_online"])
    await CitizenActivity.get_or_create(citizen=citizen, day=now.date())

    if citizen.citizenship == Citizenship.CITIZEN:
        counts = await active_day_counts(now, citizen.id)
        await apply_decay(citizen, counts.get(citizen.id, 0), now)
