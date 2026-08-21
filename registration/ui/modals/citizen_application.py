import discord_utils
from discord_utils import CheckboxGroupOption, SelectOption

from citizens.models import Citizenship
from libs.exceptions import BadRequestException, BadStateException
from libs.interactions import try_accept
from registration.duchy import Duchy
from registration.forum_posts import update_registration_message
from registration.models import Registration
from registration.texts import (
    CITIZEN_APPLICATION_MODAL_OTHER,
    CITIZEN_APPLICATION_MODAL_SELF,
    CITIZEN_APPLICATION_MODAL_SUBMITTED,
    CITIZEN_APPLICATION_MODAL_TITLE,
)
from registration.ui.modals.duchy import get_duchies


async def citizen_application_modal(registration: Registration):
    duchies = await get_duchies()
    if not duchies:
        raise BadStateException("Registration duchies/cities are not configured yet.")

    if len(duchies) > 25:
        raise BadStateException("Registration has too many duchies/cities configured.")

    return CitizenApplicationModal(
        duchies=duchies,
        registration=registration,
    )


class CitizenApplicationModal(discord_utils.ui.Modal, title=CITIZEN_APPLICATION_MODAL_TITLE):
    def __init__(
        self,
        duchies: list[Duchy],
        registration: Registration,
    ):
        super().__init__()
        self.registration = registration
        self.duchies = duchies
        texts = CITIZEN_APPLICATION_MODAL_SELF if registration.is_for_self else CITIZEN_APPLICATION_MODAL_OTHER

        self.citizenship_select = discord_utils.ui.Select(
            options=[
                SelectOption(
                    label=citizenship.value,
                    value=citizenship.name,
                    default=registration.citizenship_type == citizenship,
                )
                for citizenship in Citizenship
            ],
        )
        self.citizenship = discord_utils.ui.Label(
            text=texts.citizenship_label,
            component=self.citizenship_select,
        )

        self.in_game_name = discord_utils.ui.TextInput(
            label=texts.username_label,
            default=registration.in_game_name,
            max_length=32,
        )

        self.about = discord_utils.ui.TextInput(
            label=texts.about_label,
            style=discord_utils.TextStyle.paragraph,
            default=registration.data.get("about", ""),
            max_length=2048,
        )

        self.duchy_select = discord_utils.ui.Select(
            options=[
                SelectOption(
                    label=duchy.name,
                    emoji=duchy.emoji or None,
                    default=duchy.name == registration.data.get("duchy_name", ""),
                )
                for duchy in duchies
            ],
        )
        self.duchy = discord_utils.ui.Label(
            text=texts.duchy_label,
            component=self.duchy_select,
        )

        self.checks = discord_utils.ui.Label(
            text=texts.ack_label,
            component=discord_utils.ui.CheckboxGroup(
                options=[
                    CheckboxGroupOption(
                        label=texts.ack_law_label,
                        default=registration.id is not None,
                    ),
                    CheckboxGroupOption(
                        label=texts.ack_level_label,
                        default=registration.id is not None,
                    ),
                ],
                min_values=2,
                max_values=2,
            ),
        )

        self.add_item(self.citizenship)
        self.add_item(self.in_game_name)
        self.add_item(self.about)
        self.add_item(self.duchy)
        self.add_item(self.checks)

    async def on_submit(self, interaction: discord_utils.Interaction):
        async with try_accept(interaction) as should_process:
            if not should_process:
                return

            registration = self.registration

            if len(self.checks.component.values) != 2:
                raise BadRequestException("You must accept both acknowledgements.")

            selected_duchy = self.duchy_select.values[0]
            duchy = next((duchy for duchy in self.duchies if duchy.name == selected_duchy), None)
            if duchy is None:
                raise BadRequestException("Selected duchy/city is no longer available.")

            registration.in_game_name = str(self.in_game_name.value).strip()
            registration.citizenship_type = Citizenship[self.citizenship_select.values[0]]
            registration.data["about"] = str(self.about.value).strip()
            registration.data["duchy_name"] = duchy.name
            registration.data["duchy_mention"] = duchy.mention or ""
            registration.data["duchy_emoji"] = duchy.emoji or ""

            cog = interaction.client.get_cog("RegistrationCog")
            await cog.service.submit_citizen_application(registration)
            await update_registration_message(cog, registration)
            await interaction.edit_original_response(content=CITIZEN_APPLICATION_MODAL_SUBMITTED)
