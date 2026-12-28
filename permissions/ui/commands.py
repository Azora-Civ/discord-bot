import discord
from discord import Member

from citizens.models import Citizen
from libs.discord_utils.formatting import citizen_mention
from libs.ui.paginated import paginated_panel
from permissions.helpers import namelayer_permissions, user_permissions
from permissions.models import Permission, PermissionLevel

MAX_COMMAND_BLOCK_LENGTH = 3500
MAX_COMMAND_PER_PAGE = 25


async def permission_command_embeds(
    namelayer: str | None = None, ign: str | None = None, user: Member | None = None
) -> dict[str, object]:
    if namelayer is not None:
        actual, target = await namelayer_permissions(namelayer)
        target_by_ign = {p.ign: p for p in target}
        actual_by_ign = {p.ign: p for p in actual}

        title = f"Commands to align '{namelayer}' namelayer"
        intro = ""
        commands = await _to_commands(target_by_ign, actual_by_ign)
    else:
        ign = await Citizen.get_ign_from_user(user) or ign
        actual, target = await user_permissions(ign)
        target_by_nl = {p.namelayer: p for p in target}
        actual_by_nl = {p.namelayer: p for p in actual}

        title = "Commands to align permissions"
        intro = f"For {await citizen_mention(ign)}\n"  # a title can't show a mention
        commands = await _to_commands(target_by_nl, actual_by_nl)

    return _permission_command_embeds(title=title, intro=intro, commands=commands)


def _permission_command_embeds(title: str, intro: str, commands: list[str]) -> dict[str, object]:
    if not commands:
        return paginated_panel(
            [
                discord.Embed(
                    title=title,
                    description=f"{intro}No commands needed.",
                    color=discord.Color.green(),
                )
            ]
        )

    chunks = _chunk_commands(commands)
    total = len(chunks)

    return paginated_panel(
        [
            discord.Embed(
                title=f"{title} ({index}/{total})" if total > 1 else title,
                description=f"{intro}{len(commands)} command(s):\n```{_join_commands(chunk)}```",
                color=discord.Color.blue(),
            )
            for index, chunk in enumerate(chunks, start=1)
        ]
    )


def _chunk_commands(commands: list[str]) -> list[list[str]]:
    chunks: list[list[str]] = []
    current_chunk: list[str] = []
    current_length = 0
    current_count = 0

    for command in commands:
        command_length = len(command) + 11

        if current_chunk and (
            current_length + command_length > MAX_COMMAND_BLOCK_LENGTH or current_count + 1 > MAX_COMMAND_PER_PAGE
        ):
            chunks.append(current_chunk)
            current_chunk = []
            current_length = 0
            current_count = 0

        current_chunk.append(command)
        current_length += command_length
        current_count += 1

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


def _join_commands(commands: list[str]) -> str:
    return "```\n```".join(commands)

async def _to_commands(targets: dict[str, Permission], actuals: dict[str, Permission]):
    commands: list[str] = []
    all_keys = targets.keys() | actuals.keys()

    for key in sorted(all_keys):
        target = targets.get(key)
        actual = actuals.get(key)

        target_level = target.level if target else PermissionLevel.DEFAULT
        actual_level = actual.level if actual else PermissionLevel.DEFAULT

        cmd = await _to_command(target or actual, actual_level, target_level)
        if cmd:
            commands.append(cmd)

    return commands


async def _to_command(perm: Permission, actual_level: PermissionLevel, target_level: PermissionLevel) -> str | None:
    if target_level == actual_level:
        return None

    owner_levels = {
        PermissionLevel.PRIMARY_OWNER,
        PermissionLevel.OWNER,
    }

    if target_level in owner_levels and actual_level in owner_levels:
        return None

    if target_level == PermissionLevel.DEFAULT:
        return f"/in-game command:nlrm {perm.namelayer} {perm.ign}"

    if actual_level == PermissionLevel.DEFAULT:
        return f"/in-game command:nlip {perm.namelayer} {perm.ign} {target_level.name}"

    return f"/in-game command:nlpp {perm.namelayer} {perm.ign} {target_level.name}"
