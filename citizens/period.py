"""The days that /citizens stats covers: a month, or a range of dates. Days are in UTC, like the activity records."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from libs.exceptions import BadRequestException

MONTH_FORMATS = ("%Y-%m", "%B %Y")  # the value of a suggestion, and its name for who types it


@dataclass(frozen=True)
class Period:
    first: date
    last: date  # included
    title: str

    @property
    def start(self) -> datetime:
        return datetime.combine(self.first, time(), UTC)

    @property
    def end(self) -> datetime:
        """The moment after the last day."""
        return datetime.combine(self.last + timedelta(days=1), time(), UTC)


def day_text(day: date, *, year: bool = False) -> str:
    return f"{day.day} {day:%b %Y}" if year else f"{day.day} {day:%b}"


def parse_period(month: str | None, start: str | None, end: str | None, today: date) -> Period:
    """The chosen period, up to today. Without a choice, the current month."""
    if month is not None and (start is not None or end is not None):
        raise BadRequestException("Choose either a `month`, or a `start` and `end`, not both.")
    if end is not None and start is None:
        raise BadRequestException("An `end` also needs a `start`.")

    if start is not None:
        first = _parse_day(start)
        last = _parse_day(end) if end is not None else today
        _not_in_future(first, today)
        if last < first:
            raise BadRequestException("The `end` can't be before the `start`.")
        last = min(last, today)
        return Period(first, last, f"{day_text(first, year=True)} to {day_text(last, year=True)}")

    first = _parse_month(month) if month is not None else today.replace(day=1)
    _not_in_future(first, today)
    next_month = (first + timedelta(days=31)).replace(day=1)
    return Period(first, min(next_month - timedelta(days=1), today), f"{first:%B %Y}")


def recent_months(today: date, count: int = 12) -> list[date]:
    """The first days of the last months, newest first."""
    months = [today.replace(day=1)]
    while len(months) < count:
        months.append((months[-1] - timedelta(days=1)).replace(day=1))
    return months


def _parse_month(text: str) -> date:
    for month_format in MONTH_FORMATS:
        try:
            return datetime.strptime(text.strip(), month_format).date()
        except ValueError:
            continue
    raise BadRequestException("The month must look like `2026-12`.")


def _parse_day(text: str) -> date:
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise BadRequestException("Dates must look like `2026-12-31`.") from None


def _not_in_future(first: date, today: date) -> None:
    if first > today:
        raise BadRequestException("That period hasn't started yet.")
