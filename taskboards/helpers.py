from dataclasses import dataclass

from libs.encoding import format_duration, parse_duration
from libs.exceptions import BadRequestException, ShownException
from taskboards.models import DEFAULT_DONE_LABEL, DEFAULT_DUE_LABEL, BoardTask

MAX_TASKS = 25  # a select menu holds 25 options, and an embed 25 fields
MAX_NAME_LENGTH = 100  # a select option's label
MAX_LABEL_LENGTH = 64
SEPARATOR = "|"


@dataclass(frozen=True)
class TaskSpec:
    name: str
    interval: int


def parse_tasks(text: str) -> list[TaskSpec]:
    """One `Name | interval` per line, e.g. `Cleaning Rails | 7d`. Reports every bad line at once."""
    specs: list[TaskSpec] = []
    errors: list[str] = []
    seen: set[str] = set()

    for number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue

        name, separator, interval_text = line.rpartition(SEPARATOR)
        name = name.strip()
        interval_text = interval_text.strip()
        if not separator or not name or not interval_text:
            errors.append(f"Line {number}: expected `Name {SEPARATOR} interval`, e.g. `Cleaning Rails {SEPARATOR} 7d`.")
            continue
        if len(name) > MAX_NAME_LENGTH:
            errors.append(f"Line {number}: names can be at most {MAX_NAME_LENGTH} characters.")
            continue
        if name.casefold() in seen:
            errors.append(f"Line {number}: `{name}` is listed twice.")
            continue

        try:
            interval = parse_duration(interval_text)
        except ShownException as error:
            errors.append(f"Line {number}: {_message(error)}")
            continue

        seen.add(name.casefold())
        specs.append(TaskSpec(name, interval))

    if len(specs) > MAX_TASKS:
        errors.append(f"A board holds at most {MAX_TASKS} tasks; this lists {len(specs)}.")
    if errors:
        raise BadRequestException("Nothing was saved.\n" + "\n".join(errors))
    return specs


def format_tasks(tasks: list[BoardTask]) -> str:
    return "\n".join(f"{task.name} {SEPARATOR} {format_duration(task.interval)}" for task in tasks)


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
