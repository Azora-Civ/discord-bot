import discord_utils

from libs.exceptions import BadStateException
from libs.interactions import try_accept
from registration.helpers import require_registration_manager
from registration.models import Registration
from registration.ui.modals.citizen_application import citizen_application_modal


class RegistrationResponseView(discord_utils.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord_utils.ui.button(
        label="Edit",
        emoji="✏️",
        style=discord_utils.ButtonStyle.secondary,
        custom_id="registration_response_view:edit_citizen",
    )
    async def edit_citizen(self, interaction: discord_utils.Interaction, button: discord_utils.ui.Button):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            registration = await _get_registration(interaction)
            await require_registration_manager(interaction, registration, "edit the registration")

            await interaction.response.send_modal(await citizen_application_modal(registration))


async def _get_registration(interaction: discord_utils.Interaction):
    thread_id = interaction.channel_id
    registration = next(
        (registration for registration in await Registration.all() if registration.data.get("thread_id") == thread_id),
        None,
    )
    if registration is None:
        raise BadStateException("Registration not found")
    return registration
