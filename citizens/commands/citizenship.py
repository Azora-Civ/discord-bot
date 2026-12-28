from datetime import UTC, datetime, timedelta

import discord
from discord import app_commands

from citizens.autocomplete import ign_autocomplete
from citizens.decay import active_day_counts, decayed_citizenship
from citizens.helpers import CITIZENSHIP_CHOICES
from citizens.models import Citizen, Citizenship
from citizens.ui.citizen import citizen_panel
from libs.discord_utils.formatting import citizen_label, relative_time
from libs.discord_utils.messages import respond
from libs.discord_utils.users import is_citizen_mod
from libs.exceptions import BadRequestException, NotFoundException
from libs.interactions import try_accept
from libs.log_channel import report


@app_commands.describe(
    citizenship="The new citizenship.",
    user="Discord user of the citizen.",
    ign="In-game name of the citizen.",
    lock_days="Lock the new citizenship against decay for this many days.",
    lock_permanently="Lock the new citizenship against decay until unlocked.",
)
@app_commands.choices(citizenship=CITIZENSHIP_CHOICES)
@app_commands.autocomplete(ign=ign_autocomplete)
async def set_citizenship(
    interaction: discord.Interaction,
    citizenship: str,
    user: discord.Member | None = None,
    ign: str | None = None,
    lock_days: app_commands.Range[int, 1, 3650] | None = None,
    lock_permanently: bool = False,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        citizen = await _mod_target(interaction, user, ign)
        if lock_days is not None and lock_permanently:
            raise BadRequestException("Choose either `lock_days` or `lock_permanently`, not both.")

        now = datetime.now(UTC)
        old = citizen.citizenship
        citizen.citizenship = Citizenship(citizenship)
        if lock_days is not None or lock_permanently:
            citizen.set_lock(_lock_until(now, lock_days))
        await citizen.save()
        report(
            "Citizenship set",
            f"{citizen_label(citizen)}: {old.display_name} → **{citizen.citizenship.display_name}**. "
            f"{_lock_text(citizen)}",
            actor=interaction.user,
        )

        content = f"`{citizen.in_game_name}` is now **{citizen.citizenship.display_name}**. {_lock_text(citizen)}"
        content += await _decay_warning(citizen, now)
        await respond(interaction, ephemeral=False, content=content, **await citizen_panel(interaction, citizen))


@app_commands.describe(
    user="Discord user of the citizen.",
    ign="In-game name of the citizen.",
    days="Lock for this many days. Leave empty to lock permanently.",
)
@app_commands.autocomplete(ign=ign_autocomplete)
async def lock_citizenship(
    interaction: discord.Interaction,
    user: discord.Member | None = None,
    ign: str | None = None,
    days: app_commands.Range[int, 1, 3650] | None = None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        citizen = await _mod_target(interaction, user, ign)
        citizen.set_lock(_lock_until(datetime.now(UTC), days))
        await citizen.save(update_fields=["citizenship_locked", "citizenship_locked_until"])
        report(
            "Citizenship locked",
            f"{citizen_label(citizen)} stays **{citizen.citizenship.display_name}**. {_lock_text(citizen)}",
            actor=interaction.user,
        )

        await respond(
            interaction,
            ephemeral=False,
            content=f"`{citizen.in_game_name}` stays **{citizen.citizenship.display_name}**. {_lock_text(citizen)}",
        )


@app_commands.describe(user="Discord user of the citizen.", ign="In-game name of the citizen.")
@app_commands.autocomplete(ign=ign_autocomplete)
async def unlock_citizenship(
    interaction: discord.Interaction,
    user: discord.Member | None = None,
    ign: str | None = None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        citizen = await _mod_target(interaction, user, ign)
        citizen.set_lock(None, locked=False)
        await citizen.save(update_fields=["citizenship_locked", "citizenship_locked_until"])
        report(
            "Citizenship unlocked",
            f"{citizen_label(citizen)} ({citizen.citizenship.display_name}); activity decay applies again.",
            actor=interaction.user,
        )

        now = datetime.now(UTC)
        content = f"`{citizen.in_game_name}` is unlocked; activity decay applies again."
        content += await _decay_warning(citizen, now)
        await respond(interaction, ephemeral=False, content=content)


async def _mod_target(interaction: discord.Interaction, user: discord.Member | None, ign: str | None) -> Citizen:
    if not await is_citizen_mod(interaction):
        raise BadRequestException("You are not permitted to change citizenship.")

    citizen = await Citizen.get_from_identifiers(ign, user)
    if citizen is None:
        raise NotFoundException("Citizen not found.")
    return citizen


def _lock_until(now: datetime, days: int | None) -> datetime | None:
    return now + timedelta(days=days) if days is not None else None


def _lock_text(citizen: Citizen) -> str:
    if not citizen.lock_active(datetime.now(UTC)):
        return ""
    if citizen.citizenship_locked_until is None:
        return "Locked permanently."
    return f"Locked until {relative_time(citizen.citizenship_locked_until)}."


async def _decay_warning(citizen: Citizen, now: datetime) -> str:
    """Tell the mod when the next decay run would undo an unlocked change."""
    if citizen.lock_active(now):
        return ""

    active_days = (await active_day_counts(now, citizen.id)).get(citizen.id, 0)
    target = decayed_citizenship(citizen.citizenship, citizen.last_online, active_days, now)
    if target == citizen.citizenship:
        return ""
    return (
        f"\n⚠️ Not locked: based on their activity, decay will change this to "
        f"**{target.display_name}** within the hour. Lock it to keep it."
    )
