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


@app_commands.autocomplete(ign=player_autocomplete)
@app_commands.choices(level=[
    *(app_commands.Choice(name=level.display_name, value=level.name) for level in Level),
    app_commands.Choice(name="Automatic (from Discord roles)", value=AUTOMATIC),
])
@app_commands.describe(
    level="What they get, whatever their Discord roles say. Automatic lets the roles decide again.",
    user="Discord user of the citizen.",
    ign="In-game name, for anyone. Use this or a user, not both.",
)
async def set_level(
    interaction: discord.Interaction,
    level: str,
    user: discord.Member | None = None,
    ign: str | None = None,
) -> None:
    # Errors and details are only for who used the command, so the result is announced in a separate, public message.
    async with try_accept(interaction) as should_process:
        if not should_process:
            return

        actor_level = await manager.level_of_user(interaction.user)
        if actor_level < Level.MODERATOR or (actor_level == Level.MODERATOR and not MODS_CAN_SET.value):
            raise BadRequestException("You are not permitted to change creative access.")
        if manager.last_snapshot is None:
            # Without it, the bot can't know who it would be demoting.
            raise BadStateException("The creative server has not connected yet.")

        access = await _find(user, ign.strip() if ign else None)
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
        change = f"{name}: {before.display_name} → **{after.display_name}**{source}"
        report(
            "Creative access changed",
            change,
            actor=interaction.user,
            colour=REMOVAL if after == Level.REMOVED else discord.Colour.blurple(),
        )

        user_id = access.citizen.user_id if access.citizen else None
        added = before == Level.REMOVED and after != Level.REMOVED
        if added and user_id is None:
            note += "\nThey have no linked Discord user, so `/creative info` won't work for them. Give them the IP."
        await respond(interaction, content=change + note, allowed_mentions=discord.AllowedMentions.none())

        await respond(
            interaction,
            ephemeral=False,
            edit_original=False,
            embed=announcement(name, before, after, linked=user_id is not None),
            allowed_mentions=discord.AllowedMentions.none(),
        )


def announcement(name: str, before: Level, after: Level, linked: bool) -> discord.Embed:
    if after == Level.REMOVED:
        text = f"{name} no longer has access to the creative server."
        colour = REMOVAL
    elif before != Level.REMOVED:
        text = f"{name} is now **{after.display_name}** on the creative server."
        colour = discord.Colour.blurple()
    else:
        text = f"{name} has been added to the creative server as **{after.display_name}**."
        if linked:
            text += " Use `/creative info` to see the IP."
        colour = discord.Colour.green()
    return discord.Embed(title="Creative access", description=text, colour=colour)


async def _find(user: discord.Member | None, ign: str | None) -> CreativeAccess:
    if (user is None) == (not ign):
        raise BadRequestException("Provide either `user` or `ign`, and not both.")
    citizen = None
    if user is not None:
        citizen = await Citizen.get_or_none(user_id=user.id)
        if citizen is None:
            raise NotFoundException("That user is not a citizen. Use their in-game name (`ign`) instead.")
    try:
        access = await manager.find(ign, citizen)
    except LookupFailed:
        raise BadStateException("Mojang can't be reached to look up that name. Try again later.") from None
    if access is None:
        name = citizen.in_game_name if citizen else ign
        raise NotFoundException(
            f"No Minecraft account is called `{discord.utils.escape_markdown(name)}`. "
            "If they changed their name, use their current one."
        )
    return access
