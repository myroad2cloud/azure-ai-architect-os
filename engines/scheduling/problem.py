"""Turn confirmed assumptions and a work breakdown into a scheduling problem."""

from collections.abc import Mapping
from datetime import timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal

from engines.estimation import WorkBreakdown
from engines.scheduling.model import UNITS_PER_HOUR, PlanPosition, PlanTask, SchedulingProblem, Week
from engines.staffing import Position, WorkCalendar, block_capacity
from engines.validation.registry import Assumptions

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def calendar_from(assumptions: Assumptions, productivity: Decimal | None = None) -> WorkCalendar:
    source = assumptions.calendar
    return WorkCalendar(
        working_weekdays=frozenset(WEEKDAYS.index(d) for d in source.working_weekdays),
        holidays=frozenset(source.public_holidays),
        paid_hours_per_day=Decimal(source.paid_hours_per_day),
        productivity_factor=productivity if productivity is not None else Decimal(source.productivity_factor),
    )


def build_weeks(assumptions: Assumptions, calendar: WorkCalendar) -> tuple[Week, ...]:
    start, end = assumptions.calendar.mobilisation_date, assumptions.calendar.target_end_date
    if start.weekday() != 0:
        raise ValueError("mobilisation must be a Monday for the weekly model")
    weeks = []
    monday = start
    while monday <= end:
        last = min(monday + timedelta(6), end)
        capacity = block_capacity(monday, last, calendar)
        frozen = any(f.start <= last and monday <= f.end for f in assumptions.calendar.change_freezes)
        units = int((capacity.productive_hours * UNITS_PER_HOUR).to_integral_value(rounding=ROUND_FLOOR))
        weeks.append(Week(len(weeks), monday, capacity.committed_days, units, not frozen))
        monday += timedelta(7)
    return tuple(weeks)


def _units(hours: Decimal) -> int:
    return int((hours * UNITS_PER_HOUR).to_integral_value(rounding=ROUND_CEILING))


def position_prefix(role: str) -> str:
    return "-".join(part[:4].upper() for part in role.split("-"))


def build_problem(
    work: WorkBreakdown,
    assumptions: Assumptions,
    day_rates: Mapping[str, Decimal],
    *,
    productivity: Decimal | None = None,
    earliest_weeks: Mapping[str, int] | None = None,
) -> SchedulingProblem:
    calendar = calendar_from(assumptions, productivity)
    tasks = tuple(
        PlanTask(
            id=t.spec.id,
            role=t.spec.role,
            units=_units(t.hours),
            depends_on=t.spec.depends_on,
            max_people=t.spec.max_people,
            weekly_limit_units=None
            if t.weekly_limit_hours is None
            else int((t.weekly_limit_hours * UNITS_PER_HOUR).to_integral_value(rounding=ROUND_FLOOR)),
            cutover=t.spec.cutover,
            earliest_week=(earliest_weeks or {}).get(t.spec.id, 0),
            finish_after=t.spec.finish_after,
        )
        for t in work.tasks
    )
    retained = {r.role: r.count for r in work.spec.retained_roles}
    towers: dict[str, str] = {}
    for task in work.spec.tasks:
        towers.setdefault(task.role, task.tower)

    positions = []
    for role, count in work.spec.position_pool.items():
        if role not in day_rates:
            raise ValueError(f"no day rate for role {role}")
        cents = day_rates[role] * 100
        if cents != cents.to_integral_value() or cents < 0:
            raise ValueError(f"day rate for {role} must be a non-negative amount in whole cents")
        for number in range(1, count + 1):
            position = Position(
                position_id=f"{position_prefix(role)}-{number:02d}",
                role=role,
                # One tower and skill set per role in this model, so the split rule covers the whole role.
                tower=towers.get(role, "programme"),
                skills=frozenset({role}),
            )
            positions.append(PlanPosition(position, int(cents), retained=number <= retained.get(role, 0)))
    return SchedulingProblem(
        weeks=build_weeks(assumptions, calendar),
        tasks=tasks,
        positions=tuple(positions),
        minimum_committed_days=assumptions.policy.minimum_assignment_working_days,
        paid_hours_per_day=calendar.paid_hours_per_day,
    )
