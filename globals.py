from typing import TYPE_CHECKING

from discord import Guild

if TYPE_CHECKING:
    from .main import RoyalSteward

bot: "RoyalSteward" = None
guild: Guild = None
