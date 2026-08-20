from farms.models import Farm
from farms.names import farm_layer, layer_name, parse_interval, set_optional_text
from libs.exceptions import BadRequestException


async def set_layered_farms(
    service,
    farm_name: str,
    layers: int,
    *,
    posxyz: str | None,
    regrow_time: str | None,
    farm_time: str | None,
    requirements: str | None,
    info: str | None,
) -> tuple[str, int, int]:
    base_name, _ = farm_layer(farm_name)
    existing_farms = await service.fetch_all()
    existing_by_name = {farm.name.casefold(): farm for farm in existing_farms}
    existing_layers = _existing_layers(existing_farms, base_name)

    if layers == 0:
        return base_name, 0, await _delete_layers(service, base_name, existing_layers)

    template = _layer_template(existing_by_name, existing_layers, farm_name, base_name)
    if template is None and (posxyz is None or regrow_time is None or farm_time is None):
        raise BadRequestException(
            "New layered farms require posxyz, regrow_time, and farm_time. "
            "Existing layered farms can be updated partially."
        )

    changed_count = await _save_layers(
        service,
        existing_by_name,
        template,
        base_name,
        layers,
        posxyz=posxyz,
        regrow_time=regrow_time,
        farm_time=farm_time,
        requirements=requirements,
        info=info,
    )
    deleted_count = await _delete_extra_layers(service, existing_layers, base_name, layers)
    return base_name, changed_count, deleted_count


def _existing_layers(farms: list[Farm], base_name: str) -> list[tuple[int, Farm]]:
    return [
        (layer, farm)
        for farm in farms
        for parsed_base, layer in [farm_layer(farm.name)]
        if layer is not None and parsed_base.casefold() == base_name.casefold()
    ]


def _layer_template(
    existing_by_name: dict[str, Farm],
    existing_layers: list[tuple[int, Farm]],
    farm_name: str,
    base_name: str,
) -> Farm | None:
    return (
        existing_by_name.get(farm_name.casefold())
        or existing_by_name.get(base_name.casefold())
        or existing_by_name.get(layer_name(base_name, 1).casefold())
        or next((farm for _, farm in sorted(existing_layers, key=lambda item: item[0])), None)
    )


async def _save_layers(service, existing_by_name, template, base_name, layers, **values) -> int:
    layer_posxyz = values["posxyz"].strip() if values["posxyz"] is not None else template.posxyz
    if not layer_posxyz:
        raise BadRequestException("Farm position cannot be empty.")

    additional_data = dict(template.additional_data) if template is not None else {}
    set_optional_text(additional_data, "requirements", values["requirements"])
    set_optional_text(additional_data, "info", values["info"])

    for layer in range(1, layers + 1):
        existing_layer = existing_by_name.get(layer_name(base_name, layer).casefold())
        await service.set(
            Farm(
                name=layer_name(base_name, layer),
                posxyz=layer_posxyz,
                regrow_time=_time_value(values["regrow_time"], template, "regrow_time"),
                farm_time=_time_value(values["farm_time"], template, "farm_time"),
                started_time=(existing_layer or template).started_time if existing_layer or template else None,
                finished_time=(existing_layer or template).finished_time if existing_layer or template else None,
                additional_data=additional_data,
            )
        )
    return layers


def _time_value(value: str | None, template: Farm | None, attribute: str) -> int:
    if value is not None:
        return parse_interval(value)
    return getattr(template, attribute)


async def _delete_layers(service, base_name: str, layers: list[tuple[int, Farm]]) -> int:
    deleted_count = 0
    for _, farm in layers:
        if await service.delete_by_name(farm.name):
            deleted_count += 1
    if await service.delete_by_name(base_name):
        deleted_count += 1
    return deleted_count


async def _delete_extra_layers(service, layers: list[tuple[int, Farm]], base_name: str, keep: int) -> int:
    deleted_count = 0
    for layer, farm in layers:
        if layer > keep and await service.delete_by_name(farm.name):
            deleted_count += 1
    if await service.delete_by_name(base_name):
        deleted_count += 1
    return deleted_count
