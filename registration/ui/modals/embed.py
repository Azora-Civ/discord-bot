import json
import re
from dataclasses import asdict

import discord_utils

import config as cfg
from libs.interactions import try_accept
from libs.orm_models import KeyValue
from registration.embed_config import EmbedConfig

HEX_COLOUR_RE = re.compile(r"^#?[0-9a-fA-F]{6}$")


class RegistrationEmbedModal(discord_utils.ui.Modal, title="Edit registration embed"):
    embed_title = discord_utils.ui.TextInput(
        label="Title",
        max_length=256,
    )

    description = discord_utils.ui.TextInput(
        label="Description",
        style=discord_utils.TextStyle.paragraph,
        max_length=4000,
    )

    colour = discord_utils.ui.TextInput(
        label="Colour",
        placeholder="#5865F2",
        max_length=7,
    )

    footer = discord_utils.ui.TextInput(
        label="Footer",
        required=False,
        max_length=2048,
    )

    image_urls = discord_utils.ui.TextInput(
        label="Thumbnail URL|Image URL",
        required=False,
        max_length=2048,
    )

    def __init__(self, config: EmbedConfig):
        super().__init__()

        self.config = config

        self.embed_title.default = config.title
        self.description.default = config.description
        self.colour.default = f"#{config.colour:06X}"
        self.footer.default = config.footer or ""
        self.image_urls.default = f"{config.thumbnail_url or ''}|{config.image_url or ''}"

    async def on_submit(self, interaction: discord_utils.Interaction):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            colour_text = self.colour.value.strip()
            if not HEX_COLOUR_RE.match(colour_text):
                await interaction.response.send_message(
                    "The colour must look like `#5865F2`.",
                    ephemeral=True,
                )
                return

            colour = int(colour_text.removeprefix("#"), 16)
            thumbnail_raw, separator, image_raw = self.image_urls.value.partition("|")

            thumbnail_url = thumbnail_raw.strip() or None
            image_url = image_raw.strip() or None

            config = EmbedConfig(
                title=self.embed_title.value,
                description=self.description.value,
                colour=colour,
                footer=self.footer.value or None,
                thumbnail_url=thumbnail_url,
                image_url=image_url,
            )

            await KeyValue.update_or_create(
                defaults={"value": json.dumps(asdict(config))},
                key=cfg.REGISTRATION_EMBED_KEY,
            )

            await interaction.response.send_message(
                "Registration embed updated. New panels will use this instead.",
                embed=config.create_embed(),
                ephemeral=True,
            )
