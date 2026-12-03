"""Check a schedule against the problem without using the solver or its model."""

from collections import defaultdict
from collections.abc import Mapping
from datetime import date, timedelta

from engines.scheduling.model import Schedule, SchedulingProblem
from engines.staffing import Row, Violation, block, validate_plan


def validate_schedule(
    problem: SchedulingProblem,
    schedule: Schedule,
    other_commitments: Mapping[str, tuple[tuple[date, date], ...]] | None = None,
) -> tuple[list[Violation], list[str]]:
    """Return (violations, unknowns). Unknown is not the same as passed."""
    found: list[Violation] = []
    unknowns: list[str] = []

    def fail(code: str, detail: str, *ids: str) -> None:
        found.append(Violation(code, ids, detail))

    count = len(problem.weeks)
    planned = {p.position.position_id: p for p in problem.positions}
    returned = [s.position_id for s in schedule.positions]
    if sorted(returned) != sorted(planned):
        fail("ROWS_MISMATCH", "schedule rows do not match the candidate positions")
        return found, unknowns

    rows = [Row(planned[s.position_id].position, s.weeks) for s in schedule.positions]
    found.extend(validate_plan(rows, count))
    if found:
        return found, unknowns

    task_units: dict[str, int] = defaultdict(int)
    task_weeks: dict[str, set[int]] = defaultdict(set)
    weekly: dict[tuple[str, int], int] = defaultdict(int)
    helpers: dict[tuple[str, int], int] = defaultdict(int)
    tasks = {t.id: t for t in problem.tasks}
    programme_end = max((b[1] for s in schedule.positions if (b := block(s.weeks))), default=-1)

    for row in schedule.positions:
        item = planned[row.position_id]
        pid = row.position_id
        span = block(row.weeks)
        if item.retained and (span != (0, programme_end) or programme_end < 0):
            fail("RETAINED_NOT_COVERED", "retained position must cover the whole programme", pid)
        if span:
            days = sum(problem.weeks[w].committed_days for w in range(span[0], span[1] + 1))
            if days < problem.minimum_committed_days:
                fail("BELOW_MINIMUM", f"{days} committed days", pid)
            last = count - 1 if item.available_to is None else item.available_to
            if span[0] < item.available_from or span[1] > last:
                fail("OUTSIDE_AVAILABILITY", f"weeks {span[0] + 1} to {span[1] + 1}", pid)
            if item.person_id is None:
                unknowns.append(f"{pid}: no named person, so other commitments cannot be checked")
            elif other_commitments is None or item.person_id not in other_commitments:
                unknowns.append(f"{pid}: no availability data for {item.person_id}")
            else:
                begin = problem.weeks[span[0]].monday
                end = problem.weeks[span[1]].monday + timedelta(6)
                if any(a <= end and begin <= b for a, b in other_commitments[item.person_id]):
                    fail("PERSON_DOUBLE_BOOKED", f"{item.person_id} has an overlapping commitment", pid)
        load: dict[int, int] = defaultdict(int)
        for (task_id, week), units in row.work.items():
            task = tasks.get(task_id)
            if task is None or not 0 <= week < count or type(units) is not int or units <= 0:
                fail("BAD_WORK", f"{task_id} week {week}: {units!r}", pid)
                continue
            if item.position.role != task.role:
                fail("UNQUALIFIED", f"{task_id} requires {task.role}", pid)
            if row.weeks[week] != 1:
                fail("WORK_WITHOUT_COMMITMENT", f"{task_id} week {week + 1}", pid)
            last = count - 1 if task.latest_week is None else task.latest_week
            if not task.earliest_week <= week <= last:
                fail("OUTSIDE_TASK_WINDOW", f"{task_id} week {week + 1}", pid)
            if task.cutover and not problem.weeks[week].cutover_allowed:
                fail("CHANGE_FREEZE", f"{task_id} week {week + 1}", pid)
            load[week] += units
            task_units[task_id] += units
            task_weeks[task_id].add(week)
            weekly[task_id, week] += units
            helpers[task_id, week] += 1
        for week, units in load.items():
            if units > problem.weeks[week].capacity_units:
                fail("OVER_CAPACITY", f"week {week + 1}: {units} of {problem.weeks[week].capacity_units}", pid)

    named: dict[str, list[tuple[str, tuple[int, int]]]] = defaultdict(list)
    for row in schedule.positions:
        item = planned[row.position_id]
        if item.person_id and (span := block(row.weeks)):
            named[item.person_id].append((row.position_id, span))
    for person, spans in named.items():
        for n, (first, a) in enumerate(spans):
            for second, b in spans[n + 1 :]:
                if a[0] <= b[1] and b[0] <= a[1]:
                    fail("PERSON_DOUBLE_BOOKED", f"{person} holds two overlapping positions", first, second)

    for task in problem.tasks:
        if task_units[task.id] != task.units:
            fail("EFFORT_MISMATCH", f"{task.id}: {task_units[task.id]} of {task.units} units")
        for needed in task.depends_on:
            mine, theirs = task_weeks[task.id], task_weeks[needed]
            if mine and (not theirs or min(mine) <= max(theirs)):
                fail("DEPENDENCY", f"{task.id} starts before {needed} is complete")
        for other in task.finish_after:
            if task_weeks[task.id] and task_weeks[other] and max(task_weeks[task.id]) < max(task_weeks[other]):
                fail("FINISHES_TOO_EARLY", f"{task.id} finishes before {other}")
    for (task_id, week), units in weekly.items():
        task = tasks[task_id]
        if task.weekly_limit_units is not None and units > task.weekly_limit_units:
            fail("CONCURRENCY_LIMIT", f"{task_id} week {week + 1}")
        if helpers[task_id, week] > task.max_people:
            fail("PARALLELISM_LIMIT", f"{task_id} week {week + 1}")
    return found, unknowns
