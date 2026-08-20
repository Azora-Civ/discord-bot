from farms.ui.panels import panel_embed
from libs.discord_utils import get_message

import config as cfg


async def refresh_panel_after_change(bot) -> None:
    channel_id = await bot.db.key_values.get_int(cfg.FARMS_PANEL_CHANNEL_ID_KEY)
    message_id = await bot.db.key_values.get_int(cfg.FARMS_PANEL_MESSAGE_ID_KEY)
    if channel_id is None or message_id is None:
        return

    message = await get_message(bot, channel_id, message_id)
    if message is None:
        await bot.db.key_values.delete(cfg.FARMS_PANEL_CHANNEL_ID_KEY)
        await bot.db.key_values.delete(cfg.FARMS_PANEL_MESSAGE_ID_KEY)
        return

    await message.edit(embed=await panel_embed(bot))
