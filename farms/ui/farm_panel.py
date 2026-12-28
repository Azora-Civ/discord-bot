import discord

from farms.formatting import format_state, state_to_color
from farms.helpers import get_layers, split_farm_name
from farms.models import Farm
from libs.discord_utils.formatting import citizen_mention, relative_time
from libs.encoding import format_interval


async def farm_panel(farm_name):
    base, layer = split_farm_name(farm_name)
    target = []
    if layer is not None:
        target.append(await Farm.get_or_none(name__iexact=farm_name))
    else:
        target.extend(await get_layers(base))

    if not target:
        return _not_found_farm(farm_name)
    else:
        return await _n_farms(target)


def _not_found_farm(name):
    embed = discord.Embed(
        title=f"🌾 {name}",
        description="This farm doesn't exist.",
        color=discord.Color.red(),
    )
    return {"embed": embed}

async def _n_farms(farms: list[Farm]):
    farm = farms[0]
    lines = await get_info_lines(farm)

    if len(farms) <= 1:
        lines.extend(get_time_lines_single(farm))
    else:
        lines.extend(get_time_lines_n(farms))

    embed = discord.Embed(
        title=f"🌾 {farm.name}",
        description="\n".join(lines),
        color=state_to_color(farm.get_state()[0]),
        timestamp=discord.utils.utcnow(),
    )
    return {"embed": embed}

async def get_info_lines(farm: Farm):
    state, ready_at = farm.get_state()

    lines = [
        f"📍 **Location:** `{farm.posxyz}`",
        "",
        f"🌱 **Status:** {format_state(state, ready_at)}",
    ]

    if last_farmed_by := farm.additional_data.get("last_farmed_by"):
        farmer = discord.utils.escape_markdown(await citizen_mention(last_farmed_by))
        lines.append(f"🧑‍🌾 **Last farmed by:** {farmer}")

    if requirements := farm.additional_data.get("requirements"):
        lines.extend(["", f"**Requirements:** {requirements}"])

    if info := farm.additional_data.get("info"):
        lines.extend(["", f"**Info:** {info}"])
    return lines

def get_time_lines_single(farm: Farm):
    return [
        "",
        "⏱️ **Farm Details**",
        f"**Regrow time:** {format_interval(farm.regrow_time)}",
        f"**Time to farm:** {format_interval(farm.farm_time)}",
        "",
        "📜 **Latest Run**",
        f"**Started:** {relative_time(farm.started_time)}",
        f"**Finished:** {relative_time(farm.finished_time)}",
    ]

def get_time_lines_n(farms: list[Farm]):
    lines = [
        "",
        "**Layers:**",
    ]

    for farm in farms:
        state, ready_at = farm.get_state()
        layer = farm.get_layer()
        lines.append(f"L{layer}: {format_state(state, ready_at)}")

    return lines
