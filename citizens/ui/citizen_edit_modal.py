import discord

from citizens.models import Citizen, Citizenship
from libs.discord_utils.formatting import citizen_label, discord_mention
from libs.discord_utils.messages import respond
from libs.discord_utils.users import is_citizen_mod
from libs.exceptions import BadRequestException, ShownException
from libs.interactions import try_accept
from libs.log_channel import report


class CitizenEditModal(discord.ui.Modal, title="Edit citizen"):
    def __init__(self, citizen: Citizen):
        super().__init__()
        self.citizen = citizen

        self.in_game_name = discord.ui.TextInput(
            label="In-game name",
            default=citizen.in_game_name,
            max_length=32,
            required=True,
        )

        default_users = []
        if citizen.user_id is not None:
            default_users.append(
                discord.SelectDefaultValue(
                    id=citizen.user_id,
                    type=discord.SelectDefaultValueType.user,
                )
            )

        self.discord_user_select = discord.ui.UserSelect(
            placeholder="Select Discord user, or leave empty to unlink",
            min_values=0,
            max_values=1,
            required=False,
            default_values=default_users,
        )
        self.discord_user = discord.ui.Label(
            text="Discord user",
            component=self.discord_user_select,
        )

        self.citizenship_select = discord.ui.Select(
            options=[
                discord.SelectOption(
                    label=citizenship.display_name,
                    value=citizenship.name,
                    default=citizen.citizenship == citizenship,
                )
                for citizenship in Citizenship
            ],
        )
        self.citizenship = discord.ui.Label(
            text="Citizenship",
            component=self.citizenship_select,
        )

        self.add_item(self.in_game_name)
        self.add_item(self.discord_user)
        self.add_item(self.citizenship)

    async def on_submit(self, interaction: discord.Interaction):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            if not await is_citizen_mod(interaction):
                raise BadRequestException("You must be a mod or higher!")

            from citizens.ui.citizen import citizen_panel

            old_name, old_user_id, old_citizenship = (
                self.citizen.in_game_name,
                self.citizen.user_id,
                self.citizen.citizenship,
            )
            self.citizen.in_game_name = str(self.in_game_name.value)
            self.citizen.user_id = _selected_user_id(self.discord_user_select)
            self.citizen.citizenship = Citizenship[self.citizenship_select.values[0]]

            await self.citizen.save()
            _report_edit(interaction, self.citizen, old_name, old_user_id, old_citizenship)

            await respond(
                interaction,
                ephemeral=False,
                **await citizen_panel(interaction, self.citizen),
            )

    async def on_error(self, interaction: discord.Interaction, error: Exception):
        if isinstance(error, ShownException):
            await interaction.response.send_message(**error.data, ephemeral=True)
            return

        raise error


def _report_edit(
    interaction: discord.Interaction,
    citizen: Citizen,
    old_name: str,
    old_user_id: int | None,
    old_citizenship: Citizenship,
) -> None:
    changes = []
    if citizen.in_game_name != old_name:
        changes.append(f"In-game name: `{old_name}` → `{citizen.in_game_name}`")
    if citizen.user_id != old_user_id:
        before = discord_mention(old_user_id) or "*none*"
        after = discord_mention(citizen.user_id) or "*none*"
        changes.append(f"Discord user: {before} → {after}")
    if citizen.citizenship != old_citizenship:
        changes.append(f"Citizenship: {old_citizenship.display_name} → **{citizen.citizenship.display_name}**")
    if changes:
        report("Citizen edited", "\n".join([citizen_label(citizen), *changes]), actor=interaction.user)


def _selected_user_id(select: discord.ui.UserSelect) -> int | None:
    if not select.values:
        return None
    return select.values[0].id
