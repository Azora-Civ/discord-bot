import discord_utils

import config as cfg
from libs.exceptions import UnauthorizedException


async def require_farmers_mod(bot, interaction: discord_utils.Interaction) -> None:
    user = interaction.user
    if not isinstance(user, discord_utils.Member):
        raise UnauthorizedException("This command must be used in a guild.")

    if user.guild_permissions.administrator:
        return

    role_id = await bot.db.key_values.get_int(cfg.FARMS_MOD_ROLE_ID_KEY)
    if role_id is not None and any(role.id == role_id for role in user.roles):
        return

    raise UnauthorizedException("You are not permitted to change farms.")
