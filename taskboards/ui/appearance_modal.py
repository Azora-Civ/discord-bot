import discord

from libs.encoding import format_duration, parse_duration
from libs.exceptions import BadRequestException, ShownException
from libs.interactions import try_accept
from libs.log_channel import report
from taskboards.helpers import format_labels, parse_labels
from taskboards.models import TaskBoard
from taskboards.ui.configure_modal import require_admin

MAX_DESCRIPTION_LENGTH = 1000
COMPACT = "compact"
SHOW_INTERVAL = "show_interval"
OPEN_MARKING = "open_marking"
START_DUE = "due"
START_DONE = "done"


class AppearanceModal(discord.ui.Modal):
    def __init__(self, board: TaskBoard):
        super().__init__(title="Board options")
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
            max_values=3,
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
                discord.CheckboxGroupOption(
                    label="Everyone can mark tasks done",
                    value=OPEN_MARKING,
                    description="Not only managers. Marking due and adding tasks stays for managers.",
                    default=board.open_marking,
                ),
            ],
        )
        self.add_item(discord.ui.Label(text="Layout and access", component=self.layout_options))

        self.start_options = discord.ui.RadioGroup(
            required=True,
            options=[
                discord.RadioGroupOption(
                    label="Due",
                    value=START_DUE,
                    description="To be done right away.",
                    default=not board.start_done,
                ),
                discord.RadioGroupOption(
                    label="Done",
                    value=START_DONE,
                    description="Due for the first time after their interval.",
                    default=board.start_done,
                ),
            ],
        )
        self.add_item(
            discord.ui.Label(
                text="New repeating tasks start as",
                description="Tasks already on the board don't change. One-off tasks have their own wait time.",
                component=self.start_options,
            )
        )

        self.repost_input = discord.ui.TextInput(
            default=format_duration(board.repost_after) if board.repost_after else None,
            placeholder="30m",
            max_length=50,
            required=False,
        )
        self.add_item(
            discord.ui.Label(
                text="Move to the bottom when it is quiet for",
                description="Reposts the board below newer messages once nobody talked for this long. Empty: never.",
                component=self.repost_input,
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

            done_label, due_label = parse_labels(self.labels_input.value)
            repost_text = self.repost_input.value.strip()
            chosen = set(self.layout_options.values)
            values = dict(
                description=self.description_input.value.strip() or None,
                done_label=done_label,
                due_label=due_label,
                compact=COMPACT in chosen,
                show_interval=SHOW_INTERVAL in chosen,
                open_marking=OPEN_MARKING in chosen,
                repost_after=parse_duration(repost_text) if repost_text else None,
                start_done=self.start_options.value == START_DONE,
            )
            changes = _apply(board, **values)
            await board.save(update_fields=list(values))
            if changes:
                report(f"Task board options: {board.title}", "\n".join(changes), actor=interaction.user)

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
    if values["start_done"] != board.start_done:
        changes.append(f"New repeating tasks start as: {'done' if values['start_done'] else 'due'}")
    if values["open_marking"] != board.open_marking:
        changes.append(f"Tasks can be marked done by: {'everyone' if values['open_marking'] else 'managers'}")
    if values["repost_after"] != board.repost_after:
        after = values["repost_after"]
        changes.append(f"Moves to the bottom: {f'after {format_duration(after)} of quiet' if after else 'never'}")

    for key, value in values.items():
        setattr(board, key, value)
    return changes
