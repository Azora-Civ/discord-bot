import discord

from libs.exceptions import BadRequestException, ShownException
from libs.interactions import try_accept
from libs.log_channel import report
from taskboards.helpers import format_labels, parse_labels
from taskboards.models import TaskBoard
from taskboards.ui.configure_modal import require_admin

MAX_DESCRIPTION_LENGTH = 1000
COMPACT = "compact"
SHOW_INTERVAL = "show_interval"


class AppearanceModal(discord.ui.Modal):
    def __init__(self, board: TaskBoard):
        super().__init__(title="Board appearance")
        self.board_id = board.id

        self.description_input = discord.ui.TextInput(
            style=discord.TextStyle.paragraph,
            default=board.description or None,
            placeholder="Shown above the tasks. Markdown, links and mentions work.",
            max_length=MAX_DESCRIPTION_LENGTH,
            required=False,
        )
        self.add_item(discord.ui.Label(text="Description", component=self.description_input))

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

        self.layout_options = discord.ui.CheckboxGroup(
            required=False,
            min_values=0,
            max_values=2,
            options=[
                discord.CheckboxGroupOption(
                    label="One line per task",
                    value=COMPACT,
                    description="✅ Done Cleaning Rails · due in 3 days, instead of a grid.",
                    default=board.compact,
                ),
                discord.CheckboxGroupOption(
                    label="Show intervals",
                    value=SHOW_INTERVAL,
                    description="How often each task comes back, e.g. every 1w.",
                    default=board.show_interval,
                ),
            ],
        )
        self.add_item(discord.ui.Label(text="Layout", component=self.layout_options))

    async def on_submit(self, interaction: discord.Interaction) -> None:
        async with try_accept(interaction, defer=False) as should_process:
            if not should_process:
                return
            require_admin(interaction)

            board = await TaskBoard.get_or_none(id=self.board_id)
            if board is None:
                raise BadRequestException("This board no longer exists.")

            done_label, due_label = parse_labels(self.labels_input.value)
            chosen = set(self.layout_options.values)
            changes = _apply(
                board,
                description=self.description_input.value.strip() or None,
                done_label=done_label,
                due_label=due_label,
                compact=COMPACT in chosen,
                show_interval=SHOW_INTERVAL in chosen,
            )
            await board.save()
            if changes:
                report(f"Task board appearance: {board.title}", "\n".join(changes), actor=interaction.user)

            from taskboards.refresh import refresh_board
            from taskboards.ui.manage_panel import manage_panel

            await refresh_board(board)
            note = "Saved." if changes else "Nothing changed."
            # Opened from the manage panel, so this updates that panel in place.
            await interaction.response.edit_message(**await manage_panel(board, note=note))

    async def on_error(self, interaction: discord.Interaction, error: Exception) -> None:
        if isinstance(error, ShownException) and not interaction.response.is_done():
            await interaction.response.send_message(**error.data, ephemeral=True)
            return
        raise error


def _apply(board: TaskBoard, **values) -> list[str]:
    """Apply the new values to the board and describe what changed, for the logs channel."""
    changes = []
    if values["description"] != board.description:
        changes.append("Description changed" if values["description"] else "Description removed")
    old_labels = format_labels(board.done_label, board.due_label)
    new_labels = format_labels(values["done_label"], values["due_label"])
    if new_labels != old_labels:
        changes.append(f"Labels: `{old_labels}` → `{new_labels}`")
    if values["compact"] != board.compact:
        changes.append(f"Layout: {'one line per task' if values['compact'] else 'grid'}")
    if values["show_interval"] != board.show_interval:
        changes.append(f"Intervals: {'shown' if values['show_interval'] else 'hidden'}")

    for key, value in values.items():
        setattr(board, key, value)
    return changes
