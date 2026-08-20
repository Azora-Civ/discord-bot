from datetime import timedelta, datetime, UTC

import discord
from discord import app_commands

from citizens.autocomplete import ign_autocomplete
from citizens.models import Citizen
from citizens.ui.citizen_list import citizen_list_panel
from libs.interactions import try_accept


@app_commands.describe(
    ign="Only show citizens whose in-game name contains this text.",
    last_online_since="Oldest last-online age in days to include. Defaults to 10 years.",
    last_online_until="Newest last-online age in days to include. Use 30 to find citizens offline 30+ days.",
    has_discord="Only show citizens with or without a linked Discord user.",
)
@app_commands.autocomplete(ign=ign_autocomplete)
async def list_citizens(
    cog,
    interaction: discord.Interaction,
    ign: str | None = None,
    last_online_since: app_commands.Range[int, -1, 3650] = 3650,
    last_online_until: app_commands.Range[int, -1, 3650] = -1,
    has_discord: bool | None = None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        citizens = await Citizen.all()

        now = datetime.now(UTC)
        lower_bound = now - timedelta(days=last_online_since)
        upper_bound = now - timedelta(days=last_online_until)

        citizens = [c for c in citizens if lower_bound <= c.last_online <= upper_bound]
        if ign:
            citizens = [c for c in citizens if ign in c.in_game_name]
        if has_discord is not None:
            citizens = [c for c in citizens if (c.user_id is not None) == has_discord]


        msg = citizen_list_panel(
            citizens,
            ign_filter=ign,
            last_online_since=last_online_since if last_online_since != 3650 else None,
            last_online_until=last_online_until if last_online_until != -1 else None,
            has_discord=has_discord,
            author_id=interaction.user.id,
        )
        response = await interaction.edit_original_response(content=None, **msg)
        if view := msg.get("view"):
            view.message = response
