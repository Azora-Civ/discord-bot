import discord

from citizens.ui.panels import citizen_list_panel
from libs.interactions import try_accept


async def list_citizens(
    cog,
    interaction: discord.Interaction,
    *,
    ign: str | None,
    last_online_since: int,
    last_online_until: int,
    has_discord: bool | None,
) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        citizens = await cog.service.list_citizens(
            ign,
            last_online_since=last_online_since,
            last_online_until=last_online_until,
            has_discord=has_discord,
        )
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
