"""Mandatory scenarios 18 and 23, and the estimation formulas. All values are test fixtures."""

from datetime import date, timedelta
from decimal import Decimal as D

import pytest

from engines.commercial import gross_margin, money, price_for_margin, summarise, utilisation
from engines.estimation import adjusted_effort, base_effort, blended_complexity, pert
from engines.scheduling import Schedule, ScheduledPosition, SchedulingProblem, Week
from engines.scheduling.model import PlanPosition, PlanTask
from engines.staffing import Position


def known_case():
    weeks = tuple(Week(n, date(2027, 3, 1) + timedelta(7 * n), 5, 400, True) for n in range(3))
    positions = (
        PlanPosition(Position("AR-01", "architect", "t", frozenset()), 100005),
        PlanPosition(Position("EN-01", "engineer", "t", frozenset()), 33333),
        PlanPosition(Position("EN-02", "engineer", "t", frozenset()), 33333),
    )
    problem = SchedulingProblem(weeks, (PlanTask("T1", "architect", 400, (), 1, None, False),), positions, 1, D(8))
    schedule = Schedule(
        "optimal",
        (
            ScheduledPosition("AR-01", (1, 1, 0), {("T1", 0): 400}),
            ScheduledPosition("EN-01", (0, 1, 1)),
            ScheduledPosition("EN-02", (0, 0, 0)),
        ),
    )
    return problem, schedule


def run(problem, schedule, **overrides):
    options = {
        "cost_rates": {"architect": D("1000.05"), "engineer": D("333.33")},
        "bill_rates": {"architect": D("1500"), "engineer": D("500")},
        "contingency_rate": D("0.10"),
        "target_margin": D("0.30"),
        "minimum_margin": D("0.20"),
    }
    return summarise(problem, schedule, **{**options, **overrides})


def test_known_rates_and_durations_reconcile():  # scenario 18
    s = run(*known_case())
    assert [p.cost for p in s.positions] == [D("10000.50"), D("3333.30")]
    assert s.delivery_cost == D("13333.80")
    assert (s.contingency, s.total_cost) == (D("1333.38"), D("14667.18"))
    assert s.target_price == D("20953.11")
    assert s.tm_revenue == D("20000.00")
    assert s.tm_margin == D("0.2666")
    assert (s.committed_days, s.assigned_hours, s.unused_hours) == (20, D(40), D(120))
    assert s.idle_cost == D("5000.25") + D("3333.30")
    assert (s.unique_positions, s.peak_headcount, s.weekly_headcount) == (2, 2, (1, 2, 1))
    assert s.warnings == ()


def test_margin_floor_warning():
    assert "below the minimum" in run(*known_case(), minimum_margin=D("0.29")).warnings[0]


def test_unsolved_schedule_not_priced():
    problem, _ = known_case()
    with pytest.raises(ValueError, match="cannot price"):
        run(problem, Schedule("infeasible"))


def test_zero_and_invalid_values():  # scenario 23
    assert gross_margin(D(0), D(10)) is None
    assert utilisation(D(0), D(0)) is None
    with pytest.raises(ValueError, match="exceeds"):
        utilisation(D(1), D(0))
    for margin in ("1", "1.5", "-0.1"):
        with pytest.raises(ValueError, match="target margin"):
            price_for_margin(D(100), D(margin))
    with pytest.raises(ValueError):
        gross_margin(D(-1), D(0))
    with pytest.raises(ValueError, match="contingency"):
        run(*known_case(), contingency_rate=D("-0.1"))


def test_margin_is_not_markup_and_rounding_is_half_up():
    assert price_for_margin(D("70"), D("0.30")) == D("100.00")
    assert money(D("0.005")) == D("0.01")
    assert money(D("2.675")) == D("2.68")


def test_estimation_formulas():
    assert base_effort(500, D("6")) == D("3000")
    assert blended_complexity([(D("0.5"), D("0.8")), (D("0.35"), D("1")), (D("0.15"), D("1.5"))]) == D("0.975")
    assert adjusted_effort(D("3000"), D("0.975")) == D("2925.000")
    assert pert(D(2), D(4), D(12)) == D(5)
    for bad in (
        lambda: base_effort(-1, D(1)),
        lambda: pert(D(3), D(2), D(4)),
        lambda: blended_complexity([(D("0.5"), D(1))]),
        lambda: adjusted_effort(D(1), D(0)),
    ):
        with pytest.raises(ValueError):
            bad()
