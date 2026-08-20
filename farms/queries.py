from farms.models import Farm
from farms.names import clean_name, farm_layer
from libs.exceptions import NotFoundException


async def farm_by_name(service, name: str) -> Farm:
    farm_name = clean_name(name)
    farm = await service.find_by_name(farm_name)
    if farm is None:
        raise NotFoundException(f"Couldn't find farm: {farm_name}.")
    return farm


async def farms_for_view(service, name: str) -> tuple[str, list[tuple[int, Farm]]]:
    farm_name = clean_name(name)
    base_name, parsed_layer = farm_layer(farm_name)
    farms = await service.fetch_all()
    layers = [
        (layer, farm)
        for farm in farms
        for parsed_base, layer in [farm_layer(farm.name)]
        if layer is not None and parsed_base.casefold() == base_name.casefold()
    ]
    if layers:
        return base_name, sorted(layers, key=lambda item: item[0])

    farm = await service.find_by_name(farm_name)
    if farm is None:
        raise NotFoundException(f"Couldn't find farm: {farm_name}.")

    return base_name, [(parsed_layer or 1, farm)]
