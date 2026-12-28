"""Citizenship changes driven by snitch activity.

- Azorian -> Primary Azorian: active on PROMOTION_ACTIVE_DAYS days within the last PROMOTION_WINDOW_DAYS days.
- Primary Azorian -> Azorian: offline for PRIMARY_INACTIVE_DAYS.
- Azorian -> Resident: offline for CITIZEN_INACTIVE_DAYS.
(Thresholds are citizens.settings, editable in /config.)
Residents are never changed automatically, and a lock (see Citizen.lock_active) pauses all of this.
"""

import logging
from datetime import UTC, datetime, timedelta

from tortoise.functions import Count

from citizens import settings as citizen_settings
from citizens.models import Citizen, CitizenActivity, Citizenship
from libs.discord_utils.formatting import citizen_label, utc_based
from libs.log_channel import AUTOMATIC, lines_or_more, report

log = logging.getLogger(__name__)


def decayed_citizenship(
    citizenship: Citizenship,
    last_online: datetime,
    active_days: int,
    now: datetime,
) -> Citizenship:
    """The citizenship the rules call for. Demotions cascade, so a long absence can drop two levels."""
    offline = now - utc_based(last_online)

    primary_limit = timedelta(days=citizen_settings.PRIMARY_INACTIVE_DAYS.value)
    if citizenship == Citizenship.PRIMARY_CITIZEN and offline >= primary_limit:
        citizenship = Citizenship.CITIZEN

    if citizenship == Citizenship.CITIZEN:
        if offline >= timedelta(days=citizen_settings.CITIZEN_INACTIVE_DAYS.value):
            return Citizenship.RESIDENT
        if active_days >= citizen_settings.PROMOTION_ACTIVE_DAYS.value:
            return Citizenship.PRIMARY_CITIZEN

    return citizenship


async def active_day_counts(now: datetime, citizen_id: int | None = None) -> dict[int, int]:
    """Active days per citizen id within the promotion window (today included)."""
    first_day = (now - timedelta(days=citizen_settings.PROMOTION_WINDOW_DAYS.value - 1)).date()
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

    changes = []
    for citizen in await Citizen.exclude(citizenship=Citizenship.RESIDENT):
        old = citizen.citizenship
        try:
            if new := await apply_decay(citizen, counts.get(citizen.id, 0), now):
                changes.append(f"{citizen_label(citizen)}: {old.display_name} → **{new.display_name}**")
        except Exception:
            log.exception("Failed to apply citizenship decay to %s", citizen_label(citizen))

    if changes:
        report("Citizenship decay", lines_or_more(changes), colour=AUTOMATIC)
    return len(changes)


async def record_activity(citizen: Citizen, now: datetime | None = None) -> None:
    """Mark a citizen as seen now, and promote them right away if that earns it."""
    now = now or datetime.now(UTC)

    citizen.last_online = now
    await citizen.save(update_fields=["last_online"])
    await CitizenActivity.get_or_create(citizen=citizen, day=now.date())

    if citizen.citizenship == Citizenship.CITIZEN:
        old = citizen.citizenship
        counts = await active_day_counts(now, citizen.id)
        if new := await apply_decay(citizen, counts.get(citizen.id, 0), now):
            report(
                "Citizenship decay",
                f"{citizen_label(citizen)}: {old.display_name} → **{new.display_name}** (active enough to promote).",
                colour=AUTOMATIC,
            )
