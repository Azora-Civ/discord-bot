import json

import discord

import config as cfg
from citizens.models import Citizen
from libs.exceptions import BadRequestException
from libs.interactions import try_accept
from libs.key_value import KeyValue
from registration.embed_config import EmbedConfig
from registration.models import Registration
from registration.ui.citizen_application_modal import citizen_application_modal


async def get_embed_config():
    item = await KeyValue.get_or_none(key=cfg.REGISTRATION_EMBED_KEY)
    embed_config_json = item.value if item else None

    if embed_config_json:
        embed_config = EmbedConfig(**json.loads(embed_config_json))
    else:
        embed_config = EmbedConfig(
            title="Azora Registration", description="Register as a citizen or resident.", colour=0x3498DB
        )
    return embed_config


async def registration_panel():
    embed_config = await get_embed_config()
    embed = embed_config.create_embed()

    return {"embed": embed, "view": RegistrationView()}

class RegistrationView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Apply for Myself",
        emoji="📝",
        style=discord.ButtonStyle.primary,
        custom_id="registration_view:register_citizen",
    )
    async def register_citizen(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            citizen = await Citizen.get_or_none(user_id=interaction.user.id)
            if citizen is not None:
                raise BadRequestException("You are already registered!")

            await interaction.response.send_modal(
                await citizen_application_modal(
                    Registration(
                        poster_id=interaction.user.id,
                        is_for_self=True,
                    ),
                )
            )

    @discord.ui.button(
        label="Apply for Someone Else",
        emoji="👥",
        style=discord.ButtonStyle.secondary,
        custom_id="registration_view:register_citizen_other",
    )
    async def register_citizen_other(
        self,
        interaction: discord.Interaction,
        button: discord.ui.Button,
    ):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            citizen = await Citizen.get_or_none(user_id=interaction.user.id)
            if citizen is None:
                raise BadRequestException("You can only apply for Citizenship for someone else if you are a citizen!")

            await interaction.response.send_modal(
                await citizen_application_modal(
                    Registration(
                        poster_id=interaction.user.id,
                        is_for_self=False,
                    ),
                )
            )

