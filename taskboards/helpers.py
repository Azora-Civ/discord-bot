from dataclasses import dataclass

from libs.encoding import format_duration, parse_duration
from libs.exceptions import BadRequestException, ShownException
from taskboards.models import DEFAULT_DONE_LABEL, DEFAULT_DUE_LABEL, BoardTask

MAX_TASKS = 25  # a select menu holds 25 options, and an embed 25 fields
MAX_NAME_LENGTH = 100  # a select option's label
MAX_LABEL_LENGTH = 64
SEPARATOR = "|"
NOW_WORDS = ("", "0", "now")


@dataclass(frozen=True)
class TaskSpec:
    name: str
    interval: int
    delete_after: int | None = None  # set for one-off tasks, see BoardTask

    @property
    def one_off(self) -> bool:
        return self.delete_after is not None

    @property
    def summary(self) -> str:
        """E.g. `every 1w`, or `once, in 3d, kept 1d when done`."""
        if not self.one_off:
            return f"every {format_duration(self.interval)}"
        when = f"in {format_duration(self.interval)}" if self.interval else "now"
        return f"once, {when}, kept {_format_or_now(self.delete_after, zero='0')} when done"


def parse_tasks(text: str) -> list[TaskSpec]:
    """One task per line. Reports every bad line at once.

    - `Name | interval` repeats, e.g. `Cleaning Rails | 7d`.
    - `Name | wait | keep` is a one-off: due after `wait` (or `now`), and deleted `keep` after it is done.
    """
    specs: list[TaskSpec] = []
    errors: list[str] = []
    seen: set[str] = set()

    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        name, *times = (part.strip() for part in line.split(SEPARATOR))
        if not name or len(times) not in (1, 2) or not times[-1]:
            errors.append(
                f"Line {number}: expected `Name {SEPARATOR} interval`, e.g. `Cleaning Rails {SEPARATOR} 7d`, "
                f"or for a one-off task `Name {SEPARATOR} wait {SEPARATOR} keep`, "
                f"e.g. `Fix the gate {SEPARATOR} now {SEPARATOR} 1d`."
            )
            continue
        if len(name) > MAX_NAME_LENGTH:
            errors.append(f"Line {number}: names can be at most {MAX_NAME_LENGTH} characters.")
            continue
        if name.casefold() in seen:
            errors.append(f"Line {number}: `{name}` is listed twice.")
            continue

        try:
            if len(times) == 1:
                spec = TaskSpec(name, parse_duration(times[0]))
            else:
                spec = TaskSpec(name, _parse_or_now(times[0]), _parse_or_now(times[1]))
        except ShownException as error:
            errors.append(f"Line {number}: {_message(error)}")
            continue

        seen.add(name.casefold())
        specs.append(spec)

    if len(specs) > MAX_TASKS:
        errors.append(f"A board holds at most {MAX_TASKS} tasks; this lists {len(specs)}.")
    if errors:
        raise BadRequestException("Nothing was saved.\n" + "\n".join(errors))
    return specs


def one_off_spec(name: str, wait: str, delete_time: str) -> TaskSpec:
    name = " ".join(name.split())
    if not name or SEPARATOR in name or len(name) > MAX_NAME_LENGTH:
        raise BadRequestException(f"A task needs a name of up to {MAX_NAME_LENGTH} characters, without `{SEPARATOR}`.")
    return TaskSpec(name, _parse_or_now(wait.strip()), _parse_or_now(delete_time.strip()))


def format_tasks(tasks: list[BoardTask]) -> str:
    """The text that parse_tasks reads back."""
    return "\n".join(f" {SEPARATOR} ".join(_task_parts(task)) for task in tasks)


def _task_parts(task: BoardTask) -> list[str]:
    if not task.one_off:
        return [task.name, format_duration(task.interval)]
    return [task.name, _format_or_now(task.interval), _format_or_now(task.delete_after, zero="0")]


def _parse_or_now(text: str) -> int:
    return 0 if text.casefold() in NOW_WORDS else parse_duration(text)


def _format_or_now(seconds: int, zero: str = "now") -> str:
    return format_duration(seconds) if seconds else zero


def parse_labels(text: str) -> tuple[str, str]:
    """`done | due`, e.g. `✅ Done | 🔴 Due`. Empty means the defaults."""
    text = text.strip()
    if not text:
        return DEFAULT_DONE_LABEL, DEFAULT_DUE_LABEL

    done, separator, due = text.partition(SEPARATOR)
    done, due = done.strip(), due.strip()
    if not separator or not done or not due or SEPARATOR in due:
        raise BadRequestException(f"Nothing was saved. State labels must look like `✅ Done {SEPARATOR} ⏰ Due`.")
    if len(done) > MAX_LABEL_LENGTH or len(due) > MAX_LABEL_LENGTH:
        raise BadRequestException(f"Nothing was saved. State labels can be at most {MAX_LABEL_LENGTH} characters.")
    return done, due


def format_labels(done: str, due: str) -> str:
    return f"{done} {SEPARATOR} {due}"


def _message(error: ShownException) -> str:
    content = error.data.get("content", str(error))
    prefix = f"{error.prefix}: "
    return content[len(prefix) :] if content.startswith(prefix) else content
