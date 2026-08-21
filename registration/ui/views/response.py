import discord

from libs.exceptions import BadStateException
from libs.interactions import try_accept
from registration.helpers import require_registration_manager
from registration.models import Registration


class RegistrationResponseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Edit",
        emoji="✏️",
        style=discord.ButtonStyle.secondary,
        custom_id="registration_response_view:edit_citizen",
    )
    async def edit_citizen(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            registration = await _get_registration(interaction)
            await require_registration_manager(interaction, registration, "edit the registration")

            from registration.ui.modals.citizen_application import citizen_application_modal
            await interaction.response.send_modal(await citizen_application_modal(registration))


async def _get_registration(interaction: discord.Interaction):
    thread_id = interaction.channel_id
    registration = next(
        (registration for registration in await Registration.all() if registration.data.get("thread_id") == thread_id),
        None,
    )
    if registration is None:
        raise BadStateException("Registration not found")
    return registration
