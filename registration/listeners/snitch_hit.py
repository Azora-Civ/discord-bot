import discord

from libs.discord_utils.users import is_kira
from libs.kira import snitch_hits
from registration.models import Registration


async def handle_registration_snitch(message: discord.Message) -> None:
    if not is_kira(message.author):
        return

    for name in snitch_hits(message.content):
        await hit_registration_snitch(name)


async def hit_registration_snitch(ign: str) -> Registration | None:
    registration = await Registration.get_or_none(in_game_name=ign)
    if registration is None:
        return None
    if registration.snitch_hit:  # saving again would edit the application's post on every hit
        return registration

    registration.snitch_hit = True
    await registration.save(update_fields=["data"])
    return registration
