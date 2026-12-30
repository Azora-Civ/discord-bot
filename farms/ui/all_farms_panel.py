import discord

from farms.formatting import format_state, format_state_short
from farms.helpers import split_farm_name, split_location
from farms.models import Farm
from farms.settings import COMPACT_PANEL

NO_LOCATION = "Other"


async def all_farms_panel():
    farms = await Farm.all()

    embed = discord.Embed(
        title="Live Farm Updates",
        color=discord.Color.green(),
        timestamp=discord.utils.utcnow(),
    )

    if not farms:
        embed.description = "No farms configured."
        return {"embed": embed}

    farms = sorted(farms, key=lambda farm: farm.name)

    if COMPACT_PANEL.value:
        for name, value in _compact_panel_fields(farms):
            embed.add_field(name=name, value=value, inline=False)
    else:
        for name, value in _panel_fields(farms):
            embed.add_field(name=name, value=value, inline=True)

    embed.set_footer(
        text=f"{len(farms)} farm(s) tracked"
    )
    return {"embed": embed}

def _compact_panel_fields(farms: list[Farm]) -> list[tuple[str, str]]:
    """A field per location with a line per material, which lists the state of each layer in order."""
    # Keyed by casefolded name, as names are typed by hand; the first spelling is shown.
    locations: dict[str, tuple[str, dict[str, tuple[str, list[Farm]]]]] = {}
    for farm in farms:
        location, material = split_location(farm.get_base())
        location = location or NO_LOCATION
        _, materials = locations.setdefault(location.casefold(), (location, {}))
        _, layers = materials.setdefault(material.casefold(), (material, []))
        layers.append(farm)

    # Farms without a location go last.
    ordered = sorted(locations.items(), key=lambda item: (item[0] == NO_LOCATION.casefold(), item[0]))
    return [
        (location, "\n".join(_compact_line(*materials[key]) for key in sorted(materials)))
        for _, (location, materials) in ordered
    ]

def _compact_line(material: str, farms: list[Farm]) -> str:
    layers = sorted(farms, key=lambda farm: farm.get_layer())
    return f"**{material}:** " + " ".join(format_state_short(*farm.get_state()) for farm in layers)

def _panel_fields(farms: list[Farm]) -> list[tuple[str, str]]:
    farm_groups: dict[str, list[tuple[int, Farm]]] = {}
    unlayered_farms: list[Farm] = []

    for farm in farms:
        base_name, layer = split_farm_name(farm.name)
        if layer is None:
            farm_groups.setdefault(base_name, []).append((1, farm))
        else:
            farm_groups.setdefault(base_name, []).append((layer, farm))

    for farm in farms:
        base_name, layer = split_farm_name(farm.name)
        if layer is None and len(farm_groups[base_name]) == 1:
            unlayered_farms.append(farm)

    fields: list[tuple[str, str]] = []
    emitted_groups: set[str] = set()
    unlayered_names = {farm.name for farm in unlayered_farms}
    for farm in farms:
        if farm.name in unlayered_names:
            fields.append((farm.name, _panel_field_value(farm)))
            continue

        base_name, _ = split_farm_name(farm.name)
        if base_name in emitted_groups:
            continue

        emitted_groups.add(base_name)
        fields.append((base_name, _layered_panel_field_value(farm_groups[base_name])))

    return fields

def _panel_field_value(farm: Farm) -> str:
    state, ready_at = farm.get_state()
    return format_state(state, ready_at)

def _layered_panel_field_value(farms: list[tuple[int, Farm]]) -> str:
    ordered_farms = sorted(farms, key=lambda item: item[0])
    layer_states = [(layer, *farm.get_state()) for layer, farm in ordered_farms]

    layer_display_states = [
        (layer, format_state(state, ready_at))
        for layer, state, ready_at in layer_states
    ]
    parts = [
        f"{_format_layer_range(start, end)}: {display_state}"
        for start, end, display_state in _combine_layer_states(layer_display_states)
    ]
    return "\n".join(parts)

def _format_layer_range(start: int, end: int) -> str:
    if start == end:
        return f"L{start}"

    return f"L{start}-L{end}"

def _combine_layer_states(
    layer_states: list[tuple[int, str | None]],
) -> list[tuple[int, int, str | None]]:
    combined: list[tuple[int, int, str | None]] = []

    for layer, display_state in layer_states:
        if not combined:
            combined.append((layer, layer, display_state))
            continue

        start, end, previous_display_state = combined[-1]
        if layer == end + 1 and display_state == previous_display_state:
            combined[-1] = (start, layer, display_state)
            continue

        combined.append((layer, layer, display_state))

    return combined
