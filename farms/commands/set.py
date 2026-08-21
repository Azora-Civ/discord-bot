import discord
from discord import app_commands

from discord_utils.messages import respond
from farms.autocomplete import farm_autocomplete
from farms.helpers import get_layers, split_farm_name, farm_name
from farms.models import Farm
from farms.ui.farm_panel import farm_panel

@app_commands.autocomplete(name=farm_autocomplete)
@app_commands.describe(
    name="Farm name.",
    posxyz="Farm position, for example: 123 64 -456.",
    regrow_time="Regrow interval, for example: 12h 35m, 90m, or 30m 2h.",
    farm_time="Expected farming duration, for example: 30m.",
    requirements="Optional farming requirements.",
    info="Optional farm info.",
    layers="Optional number of farm layers to create or keep.",
)
async def set_farm(
    cog,
    interaction: discord.Interaction,
    *,
    name: str,
    posxyz: str | None,
    regrow_time: str | None,
    farm_time: str | None,
    requirements: str | None,
    info: str | None,
    layers: int | None,
) -> None:
    base, requested_layer = split_farm_name(name)
    farms = await get_layers(base)

    updates = {
        k: v for k, v in {
            "posxyz": posxyz,
            "regrow_time": regrow_time,
            "farm_time": farm_time,
            "requirements": requirements,
            "info": info,
        }.items()
        if v is not None
    }

    # name only -> delete all
    if not updates and layers is None:
        await Farm.filter(id__in=[f.id for f in farms]).delete()
        await respond(
            interaction,
            ephemeral=False,

            **await farm_panel(name)
        )
        return

    def apply(farm: Farm):
        for key, value in updates.items():
            setattr(farm, key, value)

    def can_create():
        return all(v is not None for v in (posxyz, regrow_time, farm_time))

    # no layers -> upsert one farm/layer
    if layers is None:
        layer = requested_layer or 1
        farm = next((f for f in farms if f.get_layer() == layer), None)

        if farm is None:
            if not can_create():
                raise ValueError("Missing fields required to create farm")

            farm = Farm(
                name=farm_name(base, requested_layer),
                posxyz=posxyz,
                regrow_time=regrow_time,
                farm_time=farm_time,
            )

        apply(farm)
        await farm.save()
        await respond(
            interaction,
            ephemeral=False,

            **await farm_panel(name)
        )
        return

    if layers < 1:
        raise ValueError("layers must be at least 1")

    # remove excess
    await Farm.filter(
        id__in=[f.id for f in farms if f.get_layer() > layers]
    ).delete()

    farms = [f for f in farms if f.get_layer() <= layers]
    by_layer = {f.get_layer(): f for f in farms}

    template = by_layer.get(1)

    for layer in range(1, layers + 1):
        farm = by_layer.get(layer)

        if farm is None:
            if template is None:
                if not can_create():
                    raise ValueError("Missing fields required to create farm")

                farm = Farm(
                    posxyz=posxyz,
                    regrow_time=regrow_time,
                    farm_time=farm_time,
                )
                template = farm
            else:
                farm = template.clone()

        farm.name = farm_name(base, layer if layers > 1 else None)
        apply(farm)
        await farm.save()
        await respond(
            interaction,
            ephemeral=False,

            **await farm_panel(name)
        )