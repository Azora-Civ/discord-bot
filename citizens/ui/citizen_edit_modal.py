import discord

from citizens.models import Citizen, Citizenship
from libs.discord_utils.messages import respond
from libs.discord_utils.users import is_citizen_mod
from libs.exceptions import BadRequestException
from libs.exceptions import ShownException
from libs.interactions import try_accept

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
                    label=citizenship.value,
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

            self.citizen.in_game_name = str(self.in_game_name.value)
            self.citizen.user_id = _selected_user_id(self.discord_user_select)
            self.citizen.citizenship = Citizenship[self.citizenship_select.values[0]]

            await self.citizen.save()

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


def _selected_user_id(select: discord.ui.UserSelect) -> int | None:
    if not select.values:
        return None
    return select.values[0].id
