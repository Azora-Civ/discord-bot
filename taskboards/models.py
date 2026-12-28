import time
from enum import StrEnum

from tortoise import Model, fields

DEFAULT_DONE_LABEL = "✅ Done"
DEFAULT_DUE_LABEL = "⏰ Due"


class TaskState(StrEnum):
    DONE = "done"
    DUE = "due"
    WAITING = "waiting"  # a one-off task whose time hasn't come yet


class TaskBoard(Model):
    """A live panel of tasks: repeating ones come back a set time after they were last done, one-off ones are
    deleted once done."""

    id = fields.IntField(pk=True)
    title = fields.CharField(max_length=256)
    channel_id = fields.BigIntField()
    message_id = fields.BigIntField(null=True)
    manager_role_ids = fields.JSONField(default=list)
    done_label = fields.CharField(max_length=64, default=DEFAULT_DONE_LABEL)
    due_label = fields.CharField(max_length=64, default=DEFAULT_DUE_LABEL)
    alert_channel_id = fields.BigIntField(null=True)
    description = fields.TextField(null=True)
    compact = fields.BooleanField(default=False)  # one line per task instead of a grid
    show_interval = fields.BooleanField(default=True)
    start_done = fields.BooleanField(default=False)  # new repeating tasks start as done instead of due
    open_marking = fields.BooleanField(default=False)  # everyone can mark tasks done, not only managers
    # Seconds without messages after which the board moves below the conversation; None leaves it where it is.
    repost_after = fields.IntField(null=True)
    created_at = fields.BigIntField(default=lambda: int(time.time()))

    tasks: fields.ReverseRelation["BoardTask"]

    class Meta:
        table = "task_boards"
        ordering = ("id",)

    @property
    def display_name(self) -> str:
        return f"#{self.id} {self.title}"

    async def ordered_tasks(self) -> list["BoardTask"]:
        return await BoardTask.filter(board_id=self.id).order_by("position", "id")


class BoardTask(Model):
    id = fields.IntField(pk=True)
    board: fields.ForeignKeyRelation[TaskBoard] = fields.ForeignKeyField(
        "models.TaskBoard", related_name="tasks", on_delete=fields.CASCADE
    )
    name = fields.CharField(max_length=100)
    interval = fields.IntField()  # of a one-off task: how long after added_at it becomes due
    position = fields.IntField(default=0)
    last_done_at = fields.BigIntField(null=True)
    last_done_by = fields.BigIntField(null=True)
    alerted = fields.BooleanField(default=False)
    # Only one-off tasks have this: how long they stay on the board once done.
    delete_after = fields.IntField(null=True)
    added_at = fields.BigIntField(default=lambda: int(time.time()))

    board_id: int

    class Meta:
        table = "task_board_tasks"
        ordering = ("position", "id")

    @property
    def one_off(self) -> bool:
        return self.delete_after is not None

    @property
    def completed(self) -> bool:
        """A one-off task that is done, and only stays on the board for a while to show that."""
        return self.one_off and self.last_done_at is not None

    @property
    def due_at(self) -> int | None:
        """When the task is due (again); None for a repeating one never done (or marked due)."""
        if self.one_off:
            return self.added_at + self.interval
        if self.last_done_at is None:
            return None
        return self.last_done_at + self.interval

    def state(self, now: int | None = None) -> TaskState:
        now = int(time.time()) if now is None else now
        due_at = self.due_at
        if self.one_off:
            if self.completed:
                return TaskState.DONE
            return TaskState.WAITING if due_at > now else TaskState.DUE
        if due_at is not None and due_at > now:
            return TaskState.DONE
        return TaskState.DUE

    def mark_done(self, user_id: int, now: int | None = None) -> None:
        self.last_done_at = int(time.time()) if now is None else now
        self.last_done_by = user_id
        self.alerted = False

    def mark_due(self, now: int | None = None) -> None:
        now = int(time.time()) if now is None else now
        if self.one_off and self.due_at > now:
            self.added_at = now - self.interval
        self.last_done_at = None
        self.last_done_by = None
        # Marked by hand, so nobody needs a ping about it.
        self.alerted = True
