import time

import discord

import globals
from libs.discord_utils.formatting import role_mention
from libs.exceptions import BadRequestException, ShownException
from libs.interactions import try_accept
from libs.log_channel import report
from taskboards.actions import create_task
from taskboards.helpers import MAX_TASKS, TaskSpec, format_tasks, parse_tasks
from taskboards.models import BoardTask, TaskBoard, TaskState

MAX_MANAGER_ROLES = 5
ALERT_CHANNEL_TYPES = [
    discord.ChannelType.text,
    discord.ChannelType.news,
    discord.ChannelType.public_thread,
    discord.ChannelType.private_thread,
    discord.ChannelType.news_thread,
]


def require_admin(interaction: discord.Interaction) -> None:
    user = interaction.user
    if not isinstance(user, discord.Member) or not user.guild_permissions.administrator:
        raise BadRequestException("Only admins can configure task boards.")


class ConfigureBoardModal(discord.ui.Modal):
    def __init__(self, board: TaskBoard, tasks: list[BoardTask]):
        super().__init__(title="Configure task board")
        self.board_id = board.id
        tasks = [task for task in tasks if not task.completed]
        self.opened_names = {task.name.casefold() for task in tasks}

        self.title_input = discord.ui.TextInput(default=board.title, max_length=256, required=True)
        self.add_item(discord.ui.Label(text="Title", component=self.title_input))

        self.tasks_input = discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            default=format_tasks(tasks) or None,
            placeholder="Cleaning Rails | 7d\nFix the gate | now | 1d\nHarvest the trees | 2d 12h | 1d",
            max_length=4000,
            required=False,
        )
        self.add_item(
            discord.ui.Label(
                text="Tasks",
                description="Name | repeat every (1w 2d, 12h). One-off: Name | due in (or now) | delete after done",
                component=self.tasks_input,
            )
        )

        guild = globals.guild
        existing_roles = [role_id for role_id in board.manager_role_ids if guild.get_role(role_id) is not None]
        self.roles_select = discord.ui.RoleSelect(
            placeholder="Admins only",
            min_values=0,
            max_values=MAX_MANAGER_ROLES,
            required=False,
            default_values=[
                discord.SelectDefaultValue(id=role_id, type=discord.SelectDefaultValueType.role)
                for role_id in existing_roles[:MAX_MANAGER_ROLES]
            ],
        )
        self.add_item(
            discord.ui.Label(
                text="Manager roles",
                description="Can mark tasks done or due, and get the due alerts. Admins always can.",
                component=self.roles_select,
            )
        )

        alert_defaults = []
        if board.alert_channel_id is not None and globals.bot.get_channel(board.alert_channel_id) is not None:
            alert_defaults.append(
                discord.SelectDefaultValue(id=board.alert_channel_id, type=discord.SelectDefaultValueType.channel)
            )
        self.alert_select = discord.ui.ChannelSelect(
            placeholder="No due alerts",
            channel_types=ALERT_CHANNEL_TYPES,
            min_values=0,
            max_values=1,
            required=False,
            default_values=alert_defaults,
        )
        self.add_item(
            discord.ui.Label(
                text="Due alerts channel",
                description="Pings the manager roles here when a task becomes due again. Empty turns it off.",
                component=self.alert_select,
            )
        )

    async def on_submit(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return
            require_admin(interaction)

            board = await TaskBoard.get_or_none(id=self.board_id)
            if board is None:
                raise BadRequestException("This board no longer exists.")

            specs = parse_tasks(self.tasks_input.value)

            changes = _board_changes(
                board,
                title=self.title_input.value.strip(),
                manager_role_ids=sorted(role.id for role in self.roles_select.values),
                alert_channel_id=self.alert_select.values[0].id if self.alert_select.values else None,
            )
            changes += await sync_tasks(board, specs, self.opened_names)
            await board.save(update_fields=["title", "manager_role_ids", "alert_channel_id"])

            if changes:
                report(f"Task board configured: {board.title}", "\n".join(changes), actor=interaction.user)

            from taskboards.refresh import refresh_board
            from taskboards.ui.manage_panel import manage_panel

            await refresh_board(board)
            note = "Saved." if changes else "Nothing changed."
            # The modal was opened from the manage panel, so this updates that panel in place.
            await interaction.response.edit_message(**await manage_panel(board, note=note))

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        if isinstance(error, ShownException) and not interaction.response.is_done():
            await interaction.response.send_message(**error.data, ephemeral=True)
            return
        raise error


def _board_changes(board: TaskBoard, **values) -> list[str]:
    """Apply the new values to the board and describe what changed, for the logs channel."""
    changes = []
    if values["title"] != board.title:
        changes.append(f"Title: `{board.title}` → `{values['title']}`")
    if values["manager_role_ids"] != sorted(board.manager_role_ids):
        changes.append(f"Managers: {_roles(board.manager_role_ids)} → {_roles(values['manager_role_ids'])}")
    if values["alert_channel_id"] != board.alert_channel_id:
        changes.append(f"Due alerts: {_channel(board.alert_channel_id)} → {_channel(values['alert_channel_id'])}")

    for key, value in values.items():
        setattr(board, key, value)
    return changes


async def sync_tasks(board: TaskBoard, specs: list[TaskSpec], opened_names: set[str]) -> list[str]:
    """Make the board's open tasks match the specs. Tasks are matched by name, case-insensitive, so their history
    survives reordering, interval changes and renames of other tasks. Completed one-off tasks are left alone.

    opened_names are the tasks the modal listed when it was opened. Those that are gone by now, e.g. completed, must
    not come back, and tasks that were added in the meantime must stay.
    """
    now = int(time.time())
    existing: dict[str, BoardTask] = {}
    for task in await board.ordered_tasks():
        if not task.completed:
            existing[task.name.casefold()] = task
    listed = {spec.name.casefold() for spec in specs}
    added_meanwhile = existing.keys() - listed - opened_names
    if len(specs) + len(added_meanwhile) > MAX_TASKS:
        raise BadRequestException(
            f"Nothing was saved. Tasks were added in the meantime, and a board holds at most {MAX_TASKS}."
        )
    removed = []
    changes = []

    for position, spec in enumerate(specs):
        key = spec.name.casefold()
        task = existing.pop(key, None)
        if task is None and key in opened_names:
            continue
        if task is not None and task.one_off != spec.one_off:
            removed.append(task)
            task = None
        if task is None:
            await create_task(board, spec, position)
            changes.append(f"Added: **{spec.name}** {spec.summary}")
            continue

        old = TaskSpec(task.name, task.interval, task.delete_after)
        task.name, task.interval, task.delete_after = spec.name, spec.interval, spec.delete_after
        task.position = position
        if old.summary != spec.summary:
            changes.append(f"Changed **{spec.name}**: {old.summary} → {spec.summary}")
            if task.state(now) != TaskState.DUE:
                task.alerted = False  # it may have been due before, and becomes due again
        await task.save()

    removed += [task for key, task in existing.items() if key not in added_meanwhile]
    if removed:
        await BoardTask.filter(id__in=[task.id for task in removed]).delete()
        changes += [f"Removed: **{task.name}**" for task in removed]
    return changes


def _roles(role_ids: list[int]) -> str:
    return ", ".join(role_mention(role_id) for role_id in role_ids) or "admins only"


def _channel(channel_id: int | None) -> str:
    return f"<#{channel_id}>" if channel_id is not None else "off"
