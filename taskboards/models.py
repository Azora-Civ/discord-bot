import time
from enum import StrEnum

from tortoise import Model, fields

DEFAULT_DONE_LABEL = "✅ Done"
DEFAULT_DUE_LABEL = "⏰ Due"


class TaskState(StrEnum):
    DONE = "done"
    DUE = "due"


class TaskBoard(Model):
    """A live panel of tasks that come back a set time after they were last done."""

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
    interval = fields.IntField()
    position = fields.IntField(default=0)
    last_done_at = fields.BigIntField(null=True)
    last_done_by = fields.BigIntField(null=True)
    alerted = fields.BooleanField(default=False)

    board_id: int

    class Meta:
        table = "task_board_tasks"
        ordering = ("position", "id")

    @property
    def due_at(self) -> int | None:
        """When the task is due again; None if it was never done (or was marked due)."""
        if self.last_done_at is None:
            return None
        return self.last_done_at + self.interval

    def state(self, now: int | None = None) -> TaskState:
        now = int(time.time()) if now is None else now
        due_at = self.due_at
        if due_at is not None and due_at > now:
            return TaskState.DONE
        return TaskState.DUE

    def mark_done(self, user_id: int, now: int | None = None) -> None:
        self.last_done_at = int(time.time()) if now is None else now
        self.last_done_by = user_id
        self.alerted = False

    def mark_due(self) -> None:
        self.last_done_at = None
        self.last_done_by = None
        # Marked by hand, so nobody needs a ping about it.
        self.alerted = True
