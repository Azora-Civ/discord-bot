from tortoise.signals import post_delete, post_save

import config as cfg
from farms.models import Farm
from farms.ui.all_farms_panel import all_farms_panel
from libs.discord_utils.messages import get_message
from libs.key_value import KeyValue


@post_save(Farm)
@post_delete(Farm)
async def _update_panel_on_change(*args, **kwargs):
    await refresh_panel_after_change()

async def refresh_panel_after_change() -> None:
    channel_id = await KeyValue.get_int(cfg.FARMS_PANEL_CHANNEL_ID_KEY)
    message_id = await KeyValue.get_int(cfg.FARMS_PANEL_MESSAGE_ID_KEY)
    if channel_id is None or message_id is None:
        return

    message = await get_message(channel_id, message_id)
    if message is None:
        await KeyValue.filter(key__in=[cfg.FARMS_PANEL_CHANNEL_ID_KEY, cfg.FARMS_PANEL_MESSAGE_ID_KEY]).delete()
        return

    await message.edit(**await all_farms_panel())
