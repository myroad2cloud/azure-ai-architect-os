"""Calendar effects on a committed block. All values come from the caller; there are no defaults."""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal


@dataclass(frozen=True)
class WorkCalendar:
    working_weekdays: frozenset[int]  # Monday is 0
    holidays: frozenset[date]
    paid_hours_per_day: Decimal
    productivity_factor: Decimal

    def __post_init__(self) -> None:
        if not self.working_weekdays or not self.working_weekdays <= frozenset(range(7)):
            raise ValueError("working weekdays must be a non-empty set of 0 to 6")
        if not 0 < self.paid_hours_per_day <= 24:
            raise ValueError("paid hours per day must be above 0 and at most 24")
        if not 0 < self.productivity_factor <= 1:
            raise ValueError("productivity factor must be above 0 and at most 1")


@dataclass(frozen=True)
class BlockCapacity:
    committed_days: int  # working days inside the block, including approved leave
    available_days: int  # committed days minus leave
    paid_hours: Decimal
    productive_hours: Decimal


def block_capacity(
    start: date, end: date, calendar: WorkCalendar, leave: frozenset[date] = frozenset()
) -> BlockCapacity:
    """Capacity of one continuous block, both dates included.

    Weekends and public holidays are neither committed days nor capacity. Leave stays
    committed (and paid) but supplies no capacity. None of these breaks the block.
    """
    if end < start:
        raise ValueError("block ends before it starts")
    days = (start + timedelta(n) for n in range((end - start).days + 1))
    committed = [d for d in days if d.weekday() in calendar.working_weekdays and d not in calendar.holidays]
    available = sum(d not in leave for d in committed)
    return BlockCapacity(
        committed_days=len(committed),
        available_days=available,
        paid_hours=len(committed) * calendar.paid_hours_per_day,
        productive_hours=available * calendar.paid_hours_per_day * calendar.productivity_factor,
    )
