import discord_utils

from libs.interactions import try_accept


async def approve_registration(cog, interaction: discord_utils.Interaction, *, force: bool) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        await cog._require_mod(interaction, "approve")
        registration = await cog._registration_from_thread(interaction)
        citizen = await cog.accept_registration(registration, force)
        await cog._send_permission_commands(interaction, citizen)


async def deny_registration(cog, interaction: discord_utils.Interaction) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        await cog._require_mod(interaction, "deny")
        registration = await cog._registration_from_thread(interaction)
        await cog.reject_registration(registration)
        await interaction.edit_original_response(content=f"Denied `{registration.in_game_name}`.")
