"""Data passed between the problem builder, solver and validator.

Time unit: one calendar week starting Monday. Work unit: one tenth of a productive hour.
A position is therefore mobilised on a Monday and released at the end of a week.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from engines.staffing import Position

UNITS_PER_HOUR = 10


@dataclass(frozen=True)
class Week:
    index: int
    monday: date
    committed_days: int
    capacity_units: int  # productive units one position supplies this week
    cutover_allowed: bool


@dataclass(frozen=True)
class PlanTask:
    id: str
    role: str
    units: int
    depends_on: tuple[str, ...]
    max_people: int
    weekly_limit_units: int | None
    cutover: bool
    earliest_week: int = 0
    latest_week: int | None = None  # None means the horizon
    finish_after: tuple[str, ...] = ()  # last worked week is not before that of these tasks


@dataclass(frozen=True)
class PlanPosition:
    position: Position
    day_rate_cents: int
    retained: bool = False
    available_from: int = 0
    available_to: int | None = None
    person_id: str | None = None


@dataclass(frozen=True)
class SchedulingProblem:
    weeks: tuple[Week, ...]
    tasks: tuple[PlanTask, ...]
    positions: tuple[PlanPosition, ...]
    minimum_committed_days: int
    paid_hours_per_day: Decimal


@dataclass(frozen=True)
class ScheduledPosition:
    position_id: str
    weeks: tuple[int, ...]  # 0 or 1 per week
    work: dict[tuple[str, int], int] = field(default_factory=dict)  # (task id, week) -> units


@dataclass(frozen=True)
class Schedule:
    status: str  # optimal, feasible-not-proven-optimal, infeasible, invalid, unknown
    positions: tuple[ScheduledPosition, ...] = ()
    report: dict = field(default_factory=dict)
    blockers: tuple[str, ...] = ()

    @property
    def solved(self) -> bool:
        return self.status in ("optimal", "feasible-not-proven-optimal")
