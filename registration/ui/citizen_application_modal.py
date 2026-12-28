import discord
from discord import CheckboxGroupOption, SelectOption

from citizens.models import APPLICATION_CITIZENSHIPS, Citizenship
from libs.exceptions import BadRequestException, BadStateException
from libs.interactions import try_accept
from libs.log_channel import report
from registration.helpers import applicant_label, submit_citizen_application
from registration.models import Duchy, Registration
from registration.texts import (
    CITIZEN_APPLICATION_MODAL_OTHER,
    CITIZEN_APPLICATION_MODAL_SELF,
    CITIZEN_APPLICATION_MODAL_SUBMITTED,
    CITIZEN_APPLICATION_MODAL_TITLE,
)
from registration.ui.set_duchy_modal import get_duchies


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


class CitizenApplicationModal(discord.ui.Modal, title=CITIZEN_APPLICATION_MODAL_TITLE):
    def __init__(
        self,
        duchies: list[Duchy],
        registration: Registration,
    ):
        super().__init__()
        self.registration = registration
        self.duchies = duchies
        texts = CITIZEN_APPLICATION_MODAL_SELF if registration.is_for_self else CITIZEN_APPLICATION_MODAL_OTHER

        self.citizenship_select = discord.ui.Select(
            options=[
                SelectOption(
                    label=citizenship.display_name,
                    value=citizenship.name,
                    default=registration.citizenship_type == citizenship,
                )
                for citizenship in APPLICATION_CITIZENSHIPS
            ],
        )
        self.citizenship = discord.ui.Label(
            text=texts.citizenship_label,
            component=self.citizenship_select,
        )

        self.in_game_name = discord.ui.TextInput(
            label=texts.username_label,
            default=registration.in_game_name,
            max_length=32,
        )

        self.about = discord.ui.TextInput(
            label=texts.about_label,
            style=discord.TextStyle.paragraph,
            default=registration.data.get("about", ""),
            max_length=2048,
        )

        self.duchy_select = discord.ui.Select(
            options=[
                SelectOption(
                    label=duchy.name,
                    emoji=duchy.emoji or None,
                    default=duchy.name == registration.data.get("duchy_name", ""),
                )
                for duchy in duchies
            ],
        )
        self.duchy = discord.ui.Label(
            text=texts.duchy_label,
            component=self.duchy_select,
        )

        self.checks = discord.ui.Label(
            text=texts.ack_label,
            component=discord.ui.CheckboxGroup(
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

    async def on_submit(self, interaction: discord.Interaction):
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

            before = await Registration.get_or_none(id=registration.id) if registration.id else None
            await submit_citizen_application(registration)
            if before is not None:
                _report_edit(interaction, before, registration)
            await interaction.edit_original_response(content=CITIZEN_APPLICATION_MODAL_SUBMITTED)


def _report_edit(interaction: discord.Interaction, before: Registration, after: Registration) -> None:
    changes = []
    if after.in_game_name != before.in_game_name:
        changes.append(f"In-game name: `{before.in_game_name}` → `{after.in_game_name}`")
    if after.citizenship_type != before.citizenship_type:
        changes.append(
            f"Citizenship: {before.citizenship_type.display_name} → **{after.citizenship_type.display_name}**"
        )
    if after.duchy_name != before.duchy_name:
        changes.append(f"Duchy/city: {before.duchy_name or '*none*'} → {after.duchy_name}")
    if after.about != before.about:
        changes.append("About text changed")
    if changes:
        report("Registration edited", "\n".join([applicant_label(after), *changes]), actor=interaction.user)
