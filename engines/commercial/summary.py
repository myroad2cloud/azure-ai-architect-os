"""Cost and price derived from individual schedules."""

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from engines.commercial.money import gross_margin, money, price_for_margin, utilisation
from engines.scheduling.model import UNITS_PER_HOUR, Schedule, SchedulingProblem
from engines.staffing import block


@dataclass(frozen=True)
class PositionCost:
    position_id: str
    role: str
    first_week: int
    last_week: int
    committed_days: int
    paid_hours: Decimal
    productive_hours: Decimal
    assigned_hours: Decimal
    unused_hours: Decimal
    utilisation: Decimal | None
    cost_rate: Decimal
    bill_rate: Decimal
    cost: Decimal
    billing: Decimal


@dataclass(frozen=True)
class CommercialSummary:
    positions: tuple[PositionCost, ...]
    committed_days: int
    productive_hours: Decimal
    assigned_hours: Decimal
    unused_hours: Decimal
    idle_cost: Decimal  # share of each position's cost in proportion to its unused productive hours
    delivery_cost: Decimal
    contingency: Decimal
    total_cost: Decimal
    target_price: Decimal
    target_price_margin: Decimal | None
    tm_revenue: Decimal
    tm_margin: Decimal | None
    peak_headcount: int
    unique_positions: int
    weekly_headcount: tuple[int, ...]
    last_week: int
    warnings: tuple[str, ...]


def summarise(
    problem: SchedulingProblem,
    schedule: Schedule,
    *,
    cost_rates: Mapping[str, Decimal],
    bill_rates: Mapping[str, Decimal],
    contingency_rate: Decimal,
    target_margin: Decimal,
    minimum_margin: Decimal,
) -> CommercialSummary:
    if not schedule.solved:
        raise ValueError(f"cannot price a schedule with status {schedule.status}")
    if contingency_rate < 0:
        raise ValueError("contingency cannot be negative")
    roles = {p.position.position_id: p.position.role for p in problem.positions}
    lines = []
    idle_cost = Decimal(0)
    for row in schedule.positions:
        span = block(row.weeks)
        if span is None:
            continue
        role = roles[row.position_id]
        weeks = problem.weeks[span[0] : span[1] + 1]
        days = sum(w.committed_days for w in weeks)
        productive = Decimal(sum(w.capacity_units for w in weeks)) / UNITS_PER_HOUR
        assigned = Decimal(sum(row.work.values())) / UNITS_PER_HOUR
        cost = money(cost_rates[role] * days)
        line = PositionCost(
            row.position_id,
            role,
            span[0],
            span[1],
            days,
            days * problem.paid_hours_per_day,
            productive,
            assigned,
            productive - assigned,
            utilisation(assigned, productive),
            cost_rates[role],
            bill_rates[role],
            cost,
            money(bill_rates[role] * days),
        )
        if productive:
            idle_cost += money(cost * line.unused_hours / productive)
        lines.append(line)

    delivery = sum((line.cost for line in lines), Decimal("0.00"))
    contingency = money(delivery * contingency_rate)
    total = delivery + contingency
    price = price_for_margin(total, target_margin)
    revenue = sum((line.billing for line in lines), Decimal("0.00"))
    tm_margin = gross_margin(revenue, total)
    headcount = tuple(sum(r.weeks[w] for r in schedule.positions) for w in range(len(problem.weeks)))
    warnings = []
    if tm_margin is None or tm_margin < minimum_margin:
        warnings.append(f"Time-and-materials margin {tm_margin} is below the minimum {minimum_margin}")
    return CommercialSummary(
        positions=tuple(lines),
        committed_days=sum(line.committed_days for line in lines),
        productive_hours=sum((line.productive_hours for line in lines), Decimal(0)),
        assigned_hours=sum((line.assigned_hours for line in lines), Decimal(0)),
        unused_hours=sum((line.unused_hours for line in lines), Decimal(0)),
        idle_cost=idle_cost,
        delivery_cost=delivery,
        contingency=contingency,
        total_cost=total,
        target_price=price,
        target_price_margin=gross_margin(price, total),
        tm_revenue=revenue,
        tm_margin=tm_margin,
        peak_headcount=max(headcount, default=0),
        unique_positions=len(lines),
        weekly_headcount=headcount,
        last_week=max((line.last_week for line in lines), default=-1),
        warnings=tuple(warnings),
    )
