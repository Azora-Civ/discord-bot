from urllib.parse import quote_plus

import discord

from citizens.settings import MOD_ROLE
from libs.discord_utils.formatting import role_mention
from libs.discord_utils.users import get_member
from libs.interactions import try_accept
from registration.helpers import registration_from_thread, require_registration_manager
from registration.models import Registration, RegistrationStatus
from registration.texts import CITIZEN_APPLICATION_MODAL_OTHER, CITIZEN_APPLICATION_MODAL_SELF


async def registration_panel(registration: Registration) -> dict[str, object]:
    status = {
        RegistrationStatus.ACCEPTED: "✅ Approved",
        RegistrationStatus.REJECTED: "❌ Rejected",
        RegistrationStatus.PENDING: "⌛ Pending",
    }[registration.status]
    citizenship = registration.citizenship_type.display_name

    verified = "✅ Yes" if registration.data.get("snitch_hit", False) else "❌ No"

    member = await get_member(registration.poster_id)

    texts = CITIZEN_APPLICATION_MODAL_SELF if registration.is_for_self else CITIZEN_APPLICATION_MODAL_OTHER

    if registration.is_for_self:
        applicant = f"**Minecraft Username:** `{registration.in_game_name}`\n**Discord:** <@{registration.poster_id}>"

        if member is not None:
            applicant += (
                f"\n**Discord Account Age:** "
                f"{discord.utils.format_dt(member.created_at, 'D')} "
                f"({discord.utils.format_dt(member.created_at, 'R')})"
            )
    else:
        applicant = (
            f"**Minecraft Username:** `{registration.in_game_name}`\n"
            f"**Submitted by:** <@{registration.poster_id}>\n"
            f"⚠️ This application is for **someone else**."
        )

    embed = discord.Embed(
        title=f"{citizenship} Application",
        color=discord.Color.gold(),
    )

    embed.add_field(
        name="Applicant",
        value=applicant,
        inline=False,
    )

    embed.add_field(
        name=texts.about_label,
        value=registration.data.get("about") or "No answer provided.",
        inline=False,
    )

    duchy = format_duchy(registration)

    embed.add_field(
        name=texts.duchy_label,
        value=duchy or "*No preference provided.*",
        inline=False,
    )

    encoded_ign = quote_plus(registration.in_game_name)

    embed.add_field(
        name="Background",
        value=(
            f"**NameMC:** [View](https://namemc.com/search?q={encoded_ign})\n"
            f"**CivMC Player Tracker:** [View](https://civmc.netlify.app/players/{encoded_ign})"
        ),
        inline=True,
    )

    embed.add_field(
        name="Review",
        value=(f"**Application status:** {status}\n**Snitch verified:** {verified}"),
        inline=True,
    )

    response: dict[str, object] = {
        "embed": embed,
        "view": RegistrationResponseView() if registration.status == RegistrationStatus.PENDING else None,
    }

    if registration.status == RegistrationStatus.PENDING:
        response["content"] = await mentions(registration)
    else:
        response["content"] = None

    if registration.data.get("thread_id") is None:
        response["name"] = f"{citizenship} Application - {registration.in_game_name}"

    return response


def format_duchy(registration: Registration) -> str:
    name = registration.data.get("duchy_name", "")

    if not name:
        return ""

    parts = []

    if registration.data.get("duchy_emoji"):
        parts.append(registration.data["duchy_emoji"])

    parts.append(name)

    result = " ".join(parts)

    return result


async def mentions(registration: Registration):
    admin_mention = role_mention(MOD_ROLE.value) if MOD_ROLE.value else ""
    return " ".join(
        mention
        for mention in (
            f"<@{registration.poster_id}>",
            admin_mention,
            registration.data.get("duchy_mention", ""),
        )
        if mention
    )

class RegistrationResponseView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Edit",
        emoji="✏️",
        style=discord.ButtonStyle.secondary,
        custom_id="registration_response_view:edit_citizen",
    )
    async def edit_citizen(self, interaction: discord.Interaction, button: discord.ui.Button):
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return

            registration = await registration_from_thread(interaction)
            await require_registration_manager(interaction, registration, "edit the registration")

            from registration.ui.citizen_application_modal import citizen_application_modal
            await interaction.response.send_modal(await citizen_application_modal(registration))
