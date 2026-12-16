import discord

import globals
from libs.discord_utils.formatting import role_mention
from libs.encoding import format_duration
from libs.exceptions import BadRequestException, ShownException
from libs.interactions import try_accept
from libs.log_channel import report
from taskboards.helpers import TaskSpec, format_labels, format_tasks, parse_labels, parse_tasks
from taskboards.models import BoardTask, TaskBoard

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

        self.title_input = discord.ui.TextInput(default=board.title, max_length=256, required=True)
        self.add_item(discord.ui.Label(text="Title", component=self.title_input))

        self.tasks_input = discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            default=format_tasks(tasks) or None,
            placeholder="Cleaning Rails | 7d\nRestock Furnaces | 1d 12h",
            max_length=4000,
            required=False,
        )
        self.add_item(
            discord.ui.Label(
                text="Tasks",
                description="One per line: Name | interval. Units: w, d, h, m (e.g. 7d, 1w 2d, 12h30m).",
                component=self.tasks_input,
            )
        )

        self.labels_input = discord.ui.TextInput(
            default=format_labels(board.done_label, board.due_label),
            placeholder="✅ Done | ⏰ Due",
            max_length=2 * 64 + 3,
            required=False,
        )
        self.add_item(
            discord.ui.Label(
                text="State labels",
                description="How done and due tasks are shown: done | due. Empty resets to the defaults.",
                component=self.labels_input,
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
            done_label, due_label = parse_labels(self.labels_input.value)

            changes = _board_changes(
                board,
                title=self.title_input.value.strip(),
                done_label=done_label,
                due_label=due_label,
                manager_role_ids=sorted(role.id for role in self.roles_select.values),
                alert_channel_id=self.alert_select.values[0].id if self.alert_select.values else None,
            )
            await board.save()
            changes += await _sync_tasks(board, specs)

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
    if (values["done_label"], values["due_label"]) != (board.done_label, board.due_label):
        changes.append(
            f"Labels: `{format_labels(board.done_label, board.due_label)}` → "
            f"`{format_labels(values['done_label'], values['due_label'])}`"
        )
    if values["manager_role_ids"] != sorted(board.manager_role_ids):
        changes.append(f"Managers: {_roles(board.manager_role_ids)} → {_roles(values['manager_role_ids'])}")
    if values["alert_channel_id"] != board.alert_channel_id:
        changes.append(f"Due alerts: {_channel(board.alert_channel_id)} → {_channel(values['alert_channel_id'])}")

    for key, value in values.items():
        setattr(board, key, value)
    return changes


async def _sync_tasks(board: TaskBoard, specs: list[TaskSpec]) -> list[str]:
    """Make the board's tasks match the specs. Tasks are matched by name, case-insensitive, so their history
    survives reordering, interval changes and renames of other tasks."""
    existing = {task.name.casefold(): task for task in await board.ordered_tasks()}
    changes = []

    for position, spec in enumerate(specs):
        task = existing.pop(spec.name.casefold(), None)
        if task is None:
            await BoardTask.create(board=board, name=spec.name, interval=spec.interval, position=position)
            changes.append(f"Added: **{spec.name}** every {format_duration(spec.interval)}")
            continue

        if task.interval != spec.interval:
            changes.append(
                f"Interval of **{spec.name}**: {format_duration(task.interval)} → {format_duration(spec.interval)}"
            )
        task.name, task.interval, task.position = spec.name, spec.interval, position
        await task.save()

    if existing:
        await BoardTask.filter(id__in=[task.id for task in existing.values()]).delete()
        changes += [f"Removed: **{task.name}**" for task in existing.values()]
    return changes


def _roles(role_ids: list[int]) -> str:
    return ", ".join(role_mention(role_id) for role_id in role_ids) or "admins only"


def _channel(channel_id: int | None) -> str:
    return f"<#{channel_id}>" if channel_id is not None else "off"
