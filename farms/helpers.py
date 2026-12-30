import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from farms.models import Farm

FARM_LAYER_REGEX = re.compile(r"^(?P<base>.+?)\s+L(?P<layer>\d+)$", re.IGNORECASE)

def split_farm_name(name: str) -> tuple[str, int | None]:
    if match := FARM_LAYER_REGEX.match(name.strip()):
        return match.group("base").strip(), int(match.group("layer"))

    return name, None


def split_location(base_name: str) -> tuple[str | None, str]:
    """Location (the first word) and material, e.g. `DF Dark Oak` is Dark Oak at DF. One word has no location."""
    location, _, material = base_name.strip().partition(" ")
    if not material:
        return None, location
    return location, material.strip()


def farm_name(base_name: str, layer: int | None) -> str:
    if layer is None:
        return base_name

    return f"{base_name} L{layer}"


async def get_layers(name: str) -> list["Farm"]:
    base, _ = split_farm_name(name)
    from farms.models import Farm

    candidates = await Farm.filter(name__istartswith=base)
    layers = [
        farm
        for farm in candidates
        if farm.get_base().casefold() == base.casefold()
    ]

    return sorted(layers, key=lambda farm: farm.get_layer())
