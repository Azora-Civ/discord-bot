import discord_utils

from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from registration.models import Registration
from registration.ui.modals.citizen_application import citizen_application_modal


class RegistrationView(discord_utils.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord_utils.ui.button(
        label="Apply for Myself",
        emoji="📝",
        style=discord_utils.ButtonStyle.primary,
        custom_id="registration_view:register_citizen",
    )
    async def register_citizen(
        self,
        interaction: discord_utils.Interaction,
        button: discord_utils.ui.Button,
    ):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            citizen = await interaction.client.db.citizens.fetch_by_user_id(interaction.user.id)
            if citizen is not None:
                raise BadRequestException("You are already registered!")

            await interaction.response.send_modal(
                await citizen_application_modal(
                    interaction.client.db,
                    Registration(
                        poster_id=interaction.user.id,
                        is_for_self=True,
                    ),
                )
            )

    @discord_utils.ui.button(
        label="Apply for Someone Else",
        emoji="👥",
        style=discord_utils.ButtonStyle.secondary,
        custom_id="registration_view:register_citizen_other",
    )
    async def register_citizen_other(
        self,
        interaction: discord_utils.Interaction,
        button: discord_utils.ui.Button,
    ):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            citizen = await interaction.client.db.citizens.fetch_by_user_id(interaction.user.id)
            if citizen is None:
                raise BadRequestException("You can only apply for Citizenship for someone else if you are a citizen!")

            await interaction.response.send_modal(
                await citizen_application_modal(
                    interaction.client.db,
                    Registration(
                        poster_id=interaction.user.id,
                        is_for_self=False,
                    ),
                )
            )
