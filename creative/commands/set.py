import re

import discord
from discord import app_commands

from citizens.models import Citizen
from creative.access import manager
from creative.autocomplete import player_autocomplete
from creative.link import ChangeFailed
from creative.models import CreativeAccess, Level
from creative.mojang import LookupFailed
from creative.rules import desired_level, may_set
from creative.settings import MODS_CAN_SET
from creative.ui.names import player_name
from libs.discord_utils.messages import respond
from libs.exceptions import BadRequestException, BadStateException, NotFoundException
from libs.interactions import try_accept
from libs.log_channel import REMOVAL, report

AUTOMATIC = "automatic"
MENTION_REGEX = re.compile(r"<@!?(\d+)>")


@app_commands.autocomplete(player=player_autocomplete)
@app_commands.choices(level=[
    *(app_commands.Choice(name=level.display_name, value=level.name) for level in Level),
    app_commands.Choice(name="Automatic (from Discord roles)", value=AUTOMATIC),
])
@app_commands.describe(
    player="A citizen's @mention, or an in-game name.",
    level="What they get, whatever their Discord roles say. Automatic lets the roles decide again.",
)
async def set_level(interaction: discord.Interaction, player: str, level: str) -> None:
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        actor_level = await manager.level_of_user(interaction.user)
        if actor_level < Level.MODERATOR or (actor_level == Level.MODERATOR and not MODS_CAN_SET.value):
            raise BadRequestException("You are not permitted to change creative access.")
        if manager.last_snapshot is None:
            # Without it, the bot can't know who it would be demoting.
            raise BadStateException("The creative server has not connected yet.")

        access = await _find(player.strip())
        direct = None if level == AUTOMATIC else Level[level]
        before = manager.level(access)
        after = desired_level(direct, manager.role_level(access))
        if not may_set(actor_level, MODS_CAN_SET.value, before, after):
            raise BadRequestException("Moderators can only manage spectators and builders.")

        try:
            applied = await manager.set_direct(access, direct)
            note = "" if applied else "\nThe creative server is offline; this is applied when it reconnects."
        except ChangeFailed as error:
            note = f"\n⚠️ Saved, but the server could not apply it yet: {error}"

        name = player_name(access)
        source = " (from Discord roles)" if direct is None else ""
        report(
            "Creative access changed",
            f"{name}: {before.display_name} → **{after.display_name}**{source}",
            actor=interaction.user,
            colour=REMOVAL if after == Level.REMOVED else discord.Colour.blurple(),
        )
        await respond(
            interaction,
            content=f"{name} is now **{after.display_name}**{source}.{note}",
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def _find(player: str) -> CreativeAccess:
    citizen = None
    if mention := MENTION_REGEX.fullmatch(player):
        citizen = await Citizen.get_or_none(user_id=int(mention.group(1)))
        if citizen is None:
            raise NotFoundException("That user is not a citizen. Use their in-game name instead.")
    try:
        access = await manager.find(player, citizen)
    except LookupFailed:
        raise BadStateException("Mojang can't be reached to look up that name. Try again later.") from None
    if access is None:
        name = citizen.in_game_name if citizen else player
        raise NotFoundException(
            f"No Minecraft account is called `{discord.utils.escape_markdown(name)}`. "
            "If they changed their name, use their current one."
        )
    return access
