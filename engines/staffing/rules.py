"""Independent staffing validator. See specifications/06-staffing-hard-constraints.md.

Plain Python on purpose: it must not share logic with the scheduler whose output it checks.
Allocation values arrive unconverted, so a bad value is reported instead of coerced.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from itertools import combinations

POSITION_ID = re.compile(r"[A-Z]+(-[A-Z]+)*-[0-9]{2,3}")
APPROVAL_ID = re.compile(r"APR-[0-9]{3}")


@dataclass(frozen=True)
class Position:
    position_id: str
    role: str
    tower: str
    skills: frozenset[str]


@dataclass(frozen=True)
class Row:
    position: Position
    allocation: tuple[object, ...]


@dataclass(frozen=True)
class ContinuityException:
    """A human-approved permission for two named positions to have non-overlapping blocks."""

    position_ids: frozenset[str]
    approval_id: str
    reason: str


@dataclass(frozen=True)
class Violation:
    code: str
    position_ids: tuple[str, ...]
    detail: str


def validate_row(row: Row, slot_count: int) -> list[Violation]:
    pid = row.position.position_id

    def violation(code: str, detail: str) -> Violation:
        return Violation(code, (pid,), detail)

    if len(row.allocation) != slot_count:
        return [violation("WRONG_LENGTH", f"{len(row.allocation)} values for {slot_count} slots")]
    found = []
    for index, value in enumerate(row.allocation):
        if value is None or value == "":
            found.append(violation("MISSING_VALUE", f"slot {index}"))
        # bool is a subclass of int, and 1.0 == 1: both are rejected by exact type.
        elif type(value) is not int:
            found.append(violation("NOT_INTEGER", f"slot {index}: {value!r}"))
        elif value not in (0, 1):
            found.append(violation("NOT_BINARY", f"slot {index}: {value}"))
    if found:
        return found
    assigned = [i for i, value in enumerate(row.allocation) if value == 1]
    if assigned and assigned[-1] - assigned[0] + 1 != len(assigned):
        return [violation("INTERMITTENT", "more than one assignment block")]
    return []


def block(allocation: Sequence[int]) -> tuple[int, int] | None:
    """First and last assigned slot of an already validated row, or None if unassigned."""
    assigned = [i for i, value in enumerate(allocation) if value == 1]
    return (assigned[0], assigned[-1]) if assigned else None


def validate_plan(
    rows: Sequence[Row], slot_count: int, exceptions: Sequence[ContinuityException] = ()
) -> list[Violation]:
    found: list[Violation] = []
    seen: set[str] = set()
    valid: list[Row] = []
    for row in rows:
        pid = row.position.position_id
        if not POSITION_ID.fullmatch(pid):
            found.append(Violation("BAD_ID", (pid,), "expected an ID such as MIG-ENG-01"))
        if pid in seen:
            found.append(Violation("DUPLICATE_ID", (pid,), "each position needs exactly one row"))
        seen.add(pid)
        problems = validate_row(row, slot_count)
        found.extend(problems)
        if not problems:
            valid.append(row)

    allowed = {e.position_ids for e in exceptions if APPROVAL_ID.fullmatch(e.approval_id) and e.reason.strip()}

    # APR-001: same role, skills and tower with blocks that never overlap is treated as one
    # position re-hired under a new ID, whether or not there is a gap between them.
    for first, second in combinations(valid, 2):
        a, b = first.position, second.position
        if (a.role, a.tower, a.skills) != (b.role, b.tower, b.skills):
            continue
        left, right = block(first.allocation), block(second.allocation)
        if left is None or right is None:
            continue
        if left[1] < right[0] or right[1] < left[0]:
            pair = frozenset((a.position_id, b.position_id))
            if pair not in allowed:
                found.append(
                    Violation(
                        "SPLIT_ACROSS_POSITIONS",
                        tuple(sorted(pair)),
                        "same role, skills and tower with non-overlapping blocks and no approved exception",
                    )
                )
    return found


def headcount(rows: Sequence[Row], slots: range) -> tuple[int, int]:
    """(unique people active, peak concurrent headcount) over a period of validated rows."""
    unique = sum(any(row.allocation[i] == 1 for i in slots) for row in rows)
    peak = max((sum(row.allocation[i] == 1 for row in rows) for i in slots), default=0)
    return unique, peak


def capacity_lower_bound(required_hours: Decimal, productive_hours_per_person: Decimal) -> int:
    """Fewest people that could supply the hours. A lower bound only, never a plan."""
    if required_hours < 0:
        raise ValueError("required hours cannot be negative")
    if productive_hours_per_person <= 0:
        raise ValueError("productive capacity per person must be positive")
    return int((required_hours / productive_hours_per_person).to_integral_value(rounding=ROUND_CEILING))
