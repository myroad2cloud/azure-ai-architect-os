"""Mandatory regression scenarios 1 to 8, 10 and 17, and the APR-001 continuity rule.

Calendar and rate values here are test fixtures, not engagement assumptions.
"""

from datetime import date
from decimal import Decimal

import pytest

from engines.staffing import (
    ContinuityException,
    Position,
    Row,
    WorkCalendar,
    block,
    block_capacity,
    capacity_lower_bound,
    headcount,
    validate_plan,
    validate_row,
)


def row(allocation, position_id="MIG-ENG-01", role="migration-engineer", tower="migration", skills=("rehost",)):
    return Row(Position(position_id, role, tower, frozenset(skills)), tuple(allocation))


def codes(violations):
    return {v.code for v in violations}


@pytest.mark.parametrize(
    ("allocation", "code"),
    [
        ([0.5, 1, 1], "NOT_INTEGER"),  # scenario 1
        ([-1, 1, 1], "NOT_BINARY"),  # scenario 2
        ([1, 1, 0, 1, 1], "INTERMITTENT"),  # scenario 3
        ([0, None, 1], "MISSING_VALUE"),  # scenario 6
        ([0, "", 1], "MISSING_VALUE"),
        ([0, 1.0, 1], "NOT_INTEGER"),
        ([0, True, 1], "NOT_INTEGER"),
        ([0, "1", 1], "NOT_INTEGER"),
        ([0, 2, 1], "NOT_BINARY"),
        ([0, float("nan"), 1], "NOT_INTEGER"),
    ],
)
def test_invalid_allocation_rejected(allocation, code):
    assert code in codes(validate_row(row(allocation), len(allocation)))


@pytest.mark.parametrize(
    "allocation",
    [
        [0, 1, 1, 1, 0],  # scenario 4
        [0, 0, 0],  # scenario 5
        [1, 1, 1],
        [1],
    ],
)
def test_valid_allocation_accepted(allocation):
    assert validate_row(row(allocation), len(allocation)) == []


def test_wrong_length_rejected():
    assert codes(validate_row(row([1, 1]), 3)) == {"WRONG_LENGTH"}


def test_three_engineers_need_three_rows():  # scenario 7
    three = [row([1, 1, 1], f"MIG-ENG-0{n}") for n in (1, 2, 3)]
    assert validate_plan(three, 3) == []
    assert "DUPLICATE_ID" in codes(validate_plan([three[0], three[0], three[1]], 3))


@pytest.mark.parametrize("position_id", ["migration engineers", "MIG-ENG", "x3 MIG-ENG-01"])
def test_aggregate_or_malformed_id_rejected(position_id):
    assert "BAD_ID" in codes(validate_plan([row([1], position_id)], 1))


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ([1, 1, 0, 0, 0, 0], [0, 0, 0, 0, 1, 1]),  # gap
        ([1, 1, 1, 0, 0, 0], [0, 0, 0, 1, 1, 1]),  # adjacent hand-over
        ([0, 0, 0, 0, 1, 1], [1, 1, 0, 0, 0, 0]),  # reversed order
    ],
)
def test_split_across_new_id_rejected(first, second):
    plan = [row(first, "MIG-ENG-01"), row(second, "MIG-ENG-02")]
    assert codes(validate_plan(plan, 6)) == {"SPLIT_ACROSS_POSITIONS"}


def test_overlapping_ramp_accepted():
    plan = [row([1, 1, 1, 1, 0], "MIG-ENG-01"), row([0, 0, 1, 1, 1], "MIG-ENG-02")]
    assert validate_plan(plan, 5) == []


@pytest.mark.parametrize("change", [{"role": "test-engineer"}, {"tower": "data"}, {"skills": ("replatform",)}])
def test_different_role_tower_or_skills_not_a_split(change):
    plan = [row([1, 0, 0], "MIG-ENG-01"), row([0, 0, 1], "MIG-ENG-02", **change)]
    assert validate_plan(plan, 3) == []


def test_unassigned_candidate_not_a_split():
    assert validate_plan([row([1, 1, 0], "MIG-ENG-01"), row([0, 0, 0], "MIG-ENG-02")], 3) == []


def test_approved_exception_covers_only_the_named_pair():
    plan = [row([1, 0, 0], "MIG-ENG-01"), row([0, 1, 0], "MIG-ENG-02"), row([0, 0, 1], "MIG-ENG-03")]
    exception = ContinuityException(frozenset({"MIG-ENG-01", "MIG-ENG-02"}), "APR-900", "test fixture")
    remaining = {v.position_ids for v in validate_plan(plan, 3, [exception])}
    assert remaining == {("MIG-ENG-01", "MIG-ENG-03"), ("MIG-ENG-02", "MIG-ENG-03")}


@pytest.mark.parametrize(("approval_id", "reason"), [("", "why"), ("yes", "why"), ("APR-900", "  ")])
def test_exception_without_approval_or_reason_ignored(approval_id, reason):
    plan = [row([1, 0], "MIG-ENG-01"), row([0, 1], "MIG-ENG-02")]
    exception = ContinuityException(frozenset({"MIG-ENG-01", "MIG-ENG-02"}), approval_id, reason)
    assert codes(validate_plan(plan, 2, [exception])) == {"SPLIT_ACROSS_POSITIONS"}


def test_unique_and_peak_headcount():  # scenario 17
    plan = [
        row([1, 1, 0, 0], "AZ-ARCH-01", role="azure-architect"),
        row([0, 0, 1, 1], "TF-ENG-01", role="terraform-engineer"),
    ]
    assert headcount(plan, range(4)) == (2, 1)
    assert headcount(plan, range(0)) == (0, 0)


def test_capacity_lower_bound():  # scenario 8
    assert capacity_lower_bound(Decimal("100"), Decimal("40")) == 3
    assert capacity_lower_bound(Decimal("80"), Decimal("40")) == 2
    assert capacity_lower_bound(Decimal("0"), Decimal("40")) == 0


@pytest.mark.parametrize(("hours", "capacity"), [("1", "0"), ("1", "-1"), ("-1", "40")])
def test_capacity_lower_bound_invalid(hours, capacity):
    with pytest.raises(ValueError):
        capacity_lower_bound(Decimal(hours), Decimal(capacity))


CALENDAR = WorkCalendar(
    working_weekdays=frozenset(range(5)),
    holidays=frozenset({date(2027, 1, 6)}),
    paid_hours_per_day=Decimal("8"),
    productivity_factor=Decimal("0.75"),
)


def test_holidays_and_weekends_adjust_capacity_not_continuity():  # scenario 10
    # Monday 4 to Sunday 17 January 2027: one block of 14 calendar days.
    assert block([0, *[1] * 14, 0]) == (1, 14)
    assert validate_row(row([0, *[1] * 14, 0]), 16) == []
    result = block_capacity(date(2027, 1, 4), date(2027, 1, 17), CALENDAR, leave=frozenset({date(2027, 1, 12)}))
    assert (result.committed_days, result.available_days) == (9, 8)
    assert result.paid_hours == Decimal("72")
    assert result.productive_hours == Decimal("48")


def test_weekend_only_block_has_no_capacity():
    result = block_capacity(date(2027, 1, 9), date(2027, 1, 10), CALENDAR)
    assert (result.committed_days, result.productive_hours) == (0, 0)


def test_invalid_block_and_calendar_rejected():
    with pytest.raises(ValueError, match="ends before"):
        block_capacity(date(2027, 1, 5), date(2027, 1, 4), CALENDAR)
    with pytest.raises(ValueError, match="productivity"):
        WorkCalendar(frozenset({0}), frozenset(), Decimal("8"), Decimal("0"))
