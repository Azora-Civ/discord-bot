import json

import config as cfg
from libs.orm_models import KeyValue
from registration.embed_config import EmbedConfig
from registration.ui.views.registration import RegistrationView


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
