import discord_utils

import config as cfg
from farms.models import Farm
from farms.access import require_farmers_mod
from farms.layers import set_layered_farms
from farms.names import clean_name, parse_interval, set_optional_text
from farms.ui.panels import farm_embed
from libs.exceptions import BadRequestException, NotFoundException
from libs.interactions import try_accept


async def set_farm(
    cog,
    interaction: discord_utils.Interaction,
    *,
    name: str,
    posxyz: str | None,
    regrow_time: str | None,
    farm_time: str | None,
    requirements: str | None,
    info: str | None,
    layers: int | None,
) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        await require_farmers_mod(cog.bot, interaction)

        farm_name = clean_name(name)
        if layers is not None:
            if layers < 0:
                raise BadRequestException("Layer count cannot be negative.")

            base_name, changed_count, deleted_count = await set_layered_farms(
                cog.service,
                farm_name,
                layers,
                posxyz=posxyz,
                regrow_time=regrow_time,
                farm_time=farm_time,
                requirements=requirements,
                info=info,
            )
            await cog.service.publish_changed(base_name, source="farm_layers_set")
            if layers == 0:
                await interaction.edit_original_response(
                    content=f"Deleted all `{base_name}` layers ({deleted_count} deleted).",
                )
                return

            await interaction.edit_original_response(
                content=f"Set `{base_name}` layers L1-L{layers} ({changed_count} saved, {deleted_count} deleted).",
            )
            return

        if all(value is None for value in (posxyz, regrow_time, farm_time, requirements, info)):
            deleted = await cog.service.delete_by_name(farm_name)
            if not deleted:
                raise NotFoundException(f"Couldn't find farm: {farm_name}.")

            await cog.service.publish_changed(farm_name, source="farm_deleted")
            await interaction.edit_original_response(content=f"Deleted farm `{farm_name}`.")
            return

        existing_farm = await cog.service.find_by_name(farm_name)
        if existing_farm is None and (posxyz is None or regrow_time is None or farm_time is None):
            raise BadRequestException(
                "New farms require posxyz, regrow_time, and farm_time. Existing farms can be updated partially."
            )

        additional_data = dict(existing_farm.additional_data) if existing_farm is not None else {}
        set_optional_text(additional_data, "requirements", requirements)
        set_optional_text(additional_data, "info", info)

        farm = Farm(
            name=farm_name,
            posxyz=posxyz.strip() if posxyz is not None else existing_farm.posxyz,
            regrow_time=parse_interval(regrow_time) if regrow_time is not None else existing_farm.regrow_time,
            farm_time=parse_interval(farm_time) if farm_time is not None else existing_farm.farm_time,
            started_time=existing_farm.started_time if existing_farm is not None else None,
            finished_time=existing_farm.finished_time if existing_farm is not None else None,
            additional_data=additional_data,
        )

        if not farm.posxyz:
            raise BadRequestException("Farm position cannot be empty.")

        await cog.service.set(farm)
        saved = await cog.service.find_by_name(farm.name)

        await cog.service.publish_changed(farm.name, source="farm_saved")
        await interaction.edit_original_response(
            content=None,
            embed=farm_embed(saved or farm),
        )


async def set_farmers_mod(cog, interaction: discord_utils.Interaction, *, role: discord_utils.Role) -> None:
    async with try_accept(interaction, ephemeral=False) as should_process:
        if not should_process:
            return

        if role.is_default():
            raise BadRequestException("@everyone cannot be the farmers mod role.")

        await cog.bot.db.key_values.set_int(cfg.FARMS_MOD_ROLE_ID_KEY, role.id)
        await interaction.edit_original_response(
            content=f"Farm changes can now be made by users with {role.mention}.",
        )
