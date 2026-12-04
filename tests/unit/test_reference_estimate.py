"""Reference estimate from the expert audit: one position, three weeks, USD 100 an hour, 10% contingency, 20% margin.

Two kinds of check. The engine tests pin the engine's holiday policy: a public holiday is neither committed nor paid.
The paid-holiday case is an illustration made with the library's leave argument, which the demo pipeline does not
take as an input. The page test reads the worked example on the website and compares each printed figure with the
engine output, so the page cannot drift from the engine.
"""

import re
from datetime import date, timedelta
from decimal import Decimal as D
from pathlib import Path

import pytest

from engines.commercial.summary import summarise
from engines.scheduling.model import (
    UNITS_PER_HOUR,
    PlanPosition,
    PlanTask,
    Schedule,
    ScheduledPosition,
    SchedulingProblem,
    Week,
)
from engines.staffing import Position
from engines.staffing.workdays import WorkCalendar, block_capacity

MONDAYS = [date(2027, 1, 4), date(2027, 1, 11), date(2027, 1, 18)]
HOLIDAY = frozenset({date(2027, 1, 13)})  # a Wednesday in week 2


def _run(paid_holiday: bool, hourly_rate: int):
    calendar = WorkCalendar(frozenset(range(5)), frozenset() if paid_holiday else HOLIDAY, D(8), D(1))
    leave = HOLIDAY if paid_holiday else frozenset()
    weeks = []
    for index, monday in enumerate(MONDAYS):
        capacity = block_capacity(monday, monday + timedelta(days=6), calendar, leave)
        units = int(capacity.productive_hours * UNITS_PER_HOUR)
        weeks.append(Week(index, monday, capacity.committed_days, units, True))
    position = Position("P1", "Engineer", "T", frozenset({"s"}))
    task = PlanTask("T1", "Engineer", 1040, (), 1, None, False)
    problem = SchedulingProblem(tuple(weeks), (task,), (PlanPosition(position, 80000),), 1, D(8))
    work = {("T1", 0): 400, ("T1", 1): 240, ("T1", 2): 400}
    schedule = Schedule("optimal", (ScheduledPosition("P1", (1, 1, 1), work),))
    rate = D(hourly_rate * 8)
    return summarise(
        problem,
        schedule,
        cost_rates={"Engineer": rate},
        bill_rates={"Engineer": rate},
        contingency_rate=D("0.10"),
        target_margin=D("0.20"),
        minimum_margin=D(0),
    )


@pytest.mark.parametrize(
    ("paid_holiday", "hourly", "paid_hours", "cost", "with_contingency", "price"),
    [
        (False, 100, 112, "11200.00", "12320.00", "15400.00"),
        (True, 100, 120, "12000.00", "13200.00", "16500.00"),
        (False, 110, 112, "12320.00", "13552.00", "16940.00"),
        (True, 110, 120, "13200.00", "14520.00", "18150.00"),
    ],
)
def test_reference_estimate(paid_holiday, hourly, paid_hours, cost, with_contingency, price):
    result = _run(paid_holiday, hourly)
    line = result.positions[0]
    assert line.paid_hours == paid_hours
    assert line.assigned_hours == 104
    assert line.unused_hours == 8
    figures = (str(result.delivery_cost), str(result.total_cost), str(result.target_price))
    assert figures == (cost, with_contingency, price)
    assert result.peak_headcount == 1


def test_repricing_keeps_staffing():
    assert _run(True, 100).weekly_headcount == _run(True, 110).weekly_headcount == (1, 1, 1)


SITE_PAGE = Path(__file__).resolve().parents[2] / "site" / "evidence.html"


def _worked_example_rows() -> dict[str, tuple[str, str]]:
    page = SITE_PAGE.read_text(encoding="utf-8")
    trace = page[page.index('id="trace"') :]
    table = trace[trace.index("<tbody>") : trace.index("</tbody>")]
    rows = {}
    for row in re.findall(r"<tr>(.*?)</tr>", table, flags=re.S):
        cells = re.findall(r"<td>(.*?)</td>", row)
        rows[cells[0]] = (cells[2], cells[3])
    return rows


def test_page_worked_example_matches_engine_output():
    unpaid, paid = _run(False, 100), _run(True, 100)
    unpaid_110, paid_110 = _run(False, 110), _run(True, 110)
    expected = {
        "Paid hours": (unpaid.positions[0].paid_hours, paid.positions[0].paid_hours),
        "Planned work": (unpaid.positions[0].assigned_hours, paid.positions[0].assigned_hours),
        "Paid idle hours": (unpaid.positions[0].unused_hours, paid.positions[0].unused_hours),
        "Cost": (unpaid.delivery_cost, paid.delivery_cost),
        "Cost with contingency": (unpaid.total_cost, paid.total_cost),
        "Price": (unpaid.target_price, paid.target_price),
        "Price at USD 110, same plan": (unpaid_110.target_price, paid_110.target_price),
    }
    rows = _worked_example_rows()
    assert set(rows) == set(expected)
    for step, pair in expected.items():
        assert rows[step] == tuple(f"{value:,.0f}" for value in pair), step


def test_page_separates_engine_policy_from_the_paid_holiday_illustration():
    page = SITE_PAGE.read_text(encoding="utf-8")
    assert "Engine policy: holiday unpaid" in page
    assert "Illustration only: holiday paid" in page
    assert "does not take leave as an input" in page
