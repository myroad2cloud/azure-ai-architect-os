"""Mandatory scenarios 9 and 11 to 16, plus independent-validator checks. All values are test fixtures."""

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

import pytest
from ortools.sat.python import cp_model

from engines.scheduling import (
    Schedule,
    ScheduledPosition,
    SchedulingProblem,
    SolverSettings,
    Week,
    solve,
    validate_schedule,
)
from engines.scheduling.model import PlanPosition, PlanTask
from engines.staffing import Position

SETTINGS = SolverSettings(deterministic_time_per_stage=10, wall_time_per_stage=20)
START = date(2027, 3, 1)


def weeks(count, frozen=()):
    return tuple(Week(n, START + timedelta(7 * n), 5, 400, n not in frozen) for n in range(count))


def position(pid, role="architect", rate=100_00, **kwargs):
    return PlanPosition(Position(pid, role, "tower", frozenset({role})), rate, **kwargs)


def task(tid="T1", role="architect", units=400, depends_on=(), **kwargs):
    defaults = {"max_people": 4, "weekly_limit_units": None, "cutover": False}
    return PlanTask(tid, role, units, tuple(depends_on), **{**defaults, **kwargs})


def problem(tasks, positions, count=6, frozen=(), minimum=1):
    return SchedulingProblem(weeks(count, frozen), tuple(tasks), tuple(positions), minimum, Decimal("8"))


def solved(p):
    schedule = solve(p, SETTINGS)
    assert schedule.solved, schedule.blockers
    violations, _ = validate_schedule(p, schedule)
    assert violations == []
    return schedule


def codes(p, schedule, **kwargs):
    return {v.code for v in validate_schedule(p, schedule, **kwargs)[0]}


def manual(p, rows):
    """rows: position id -> (week flags, {(task, week): units})"""
    return Schedule(
        "optimal",
        tuple(
            ScheduledPosition(
                item.position.position_id, *rows.get(item.position.position_id, ((0,) * len(p.weeks), {}))
            )
            for item in p.positions
        ),
    )


def test_same_specialist_retained_across_gap_with_idle_time():  # scenario 9
    p = problem(
        [task("T1", units=800, latest_week=1), task("T2", units=800, earliest_week=4)],
        [position("AR-01"), position("AR-02")],
    )
    schedule = solved(p)
    assigned = [row for row in schedule.positions if any(row.weeks)]
    assert len(assigned) == 1
    assert assigned[0].weeks == (1, 1, 1, 1, 1, 1)
    committed_days = sum(5 * flag for flag in assigned[0].weeks)
    used_units = sum(assigned[0].work.values())
    assert (committed_days, (committed_days * 80 - used_units) / 80) == (30, 10)
    assert schedule.status == "optimal"
    assert schedule.report["stages"][0]["value"] == 30 * 100_00


def test_unqualified_assignment_rejected():  # scenario 11
    p = problem([task(role="engineer")], [position("AR-01"), position("EN-01", role="engineer")], count=1)
    bad = manual(p, {"AR-01": ((1,), {("T1", 0): 400})})
    assert "UNQUALIFIED" in codes(p, bad)
    assert [r.position_id for r in solved(p).positions if r.work] == ["EN-01"]


def landing_zone_problem():
    return problem(
        [task("LZ", units=800), task("MIG", units=400, depends_on=["LZ"], cutover=True)],
        [position("AR-01"), position("AR-02")],
        count=4,
    )


def test_migration_before_landing_zone_rejected():  # scenario 12
    p = landing_zone_problem()
    bad = manual(p, {"AR-01": ((1, 1, 1, 0), {("MIG", 0): 400, ("LZ", 1): 400, ("LZ", 2): 400})})
    assert "DEPENDENCY" in codes(p, bad)
    schedule = solved(p)
    lz = [w for r in schedule.positions for (t, w) in r.work if t == "LZ"]
    migration = [w for r in schedule.positions for (t, w) in r.work if t == "MIG"]
    assert min(migration) > max(lz)


def test_availability_respected_and_checked():  # scenario 13
    p = problem(
        [task()],
        [position("AR-01", available_from=0, available_to=0, rate=1_00), position("AR-02", available_from=2)],
        count=4,
    )
    bad = manual(p, {"AR-01": ((0, 1, 0, 0), {("T1", 1): 400})})
    assert "OUTSIDE_AVAILABILITY" in codes(p, bad)
    assert solved(p).positions[0].weeks == (1, 0, 0, 0)


def test_named_person_conflict_rejected_and_unknown_flagged():  # scenario 14
    named = position("AR-01", person_id="person-x")
    p = problem([task()], [named], count=1)
    plan = manual(p, {"AR-01": ((1,), {("T1", 0): 400})})
    clash = {"person-x": ((START, START + timedelta(2)),)}
    assert "PERSON_DOUBLE_BOOKED" in codes(p, plan, other_commitments=clash)
    violations, unknown = validate_schedule(p, plan, {"person-x": ()})
    assert (violations, unknown) == ([], [])
    violations, unknown = validate_schedule(p, plan)
    assert violations == [] and "no availability data" in unknown[0]
    unnamed = problem([task()], [position("AR-01")], count=1)
    assert "no named person" in validate_schedule(unnamed, plan)[1][0]


def test_one_person_in_two_overlapping_positions_rejected():
    p = problem(
        [task("T1"), task("T2", role="engineer")],
        [position("AR-01", person_id="x"), position("EN-01", role="engineer", person_id="x")],
        count=1,
    )
    plan = manual(p, {"AR-01": ((1,), {("T1", 0): 400}), "EN-01": ((1,), {("T2", 0): 400})})
    assert "PERSON_DOUBLE_BOOKED" in codes(p, plan)


def test_impossible_deadline_reports_infeasible_with_alternatives():  # scenario 15
    schedule = solve(problem([task(units=4000, max_people=1)], [position("AR-01")], count=2), SETTINGS)
    assert schedule.status == "infeasible" and not schedule.positions
    assert "T1 cannot finish" in schedule.blockers[0]
    assert any(b.startswith("alternative:") for b in schedule.blockers)


def test_infeasibility_proved_by_solver():
    # Each task fits alone, but one person cannot do both in the single week.
    schedule = solve(problem([task("T1"), task("T2")], [position("AR-01")], count=1), SETTINGS)
    assert schedule.status == "infeasible" and schedule.report["proof"] == "solver"


def test_feasible_without_proof_is_not_called_optimal(monkeypatch):  # scenario 16
    real = cp_model.CpSolver.solve

    def unproven(self, model, *args):
        result = real(self, model, *args)
        return cp_model.FEASIBLE if result == cp_model.OPTIMAL else result

    monkeypatch.setattr(cp_model.CpSolver, "solve", unproven)
    assert solve(problem([task()], [position("AR-01")], count=1), SETTINGS).status == "feasible-not-proven-optimal"


def test_change_freeze_respected():
    p = problem([task(units=400, cutover=True)], [position("AR-01")], count=2, frozen={0})
    assert solved(p).positions[0].weeks == (0, 1)
    assert "CHANGE_FREEZE" in codes(p, manual(p, {"AR-01": ((1, 0), {("T1", 0): 400})}))


def test_retained_position_spans_programme():
    p = problem(
        [task(role="engineer", units=800, max_people=1)],
        [position("PM-01", role="manager", retained=True), position("EN-01", role="engineer")],
        count=4,
    )
    schedule = solved(p)
    assert schedule.positions[0].weeks == schedule.positions[1].weeks
    assert sum(schedule.positions[0].weeks) == 2


def test_minimum_commitment_applied():
    p = problem([task(units=100)], [position("AR-01")], count=4, minimum=10)
    assert sum(solved(p).positions[0].weeks) == 2
    assert "BELOW_MINIMUM" in codes(p, manual(p, {"AR-01": ((1, 0, 0, 0), {("T1", 0): 100})}))


def test_split_rule_enforced_by_solver_and_validator():
    p = problem(
        [task("T1", latest_week=0), task("T2", earliest_week=2)], [position("AR-01"), position("AR-02")], count=3
    )
    schedule = solved(p)
    assert sum(any(r.weeks) for r in schedule.positions) == 1
    split = manual(p, {"AR-01": ((1, 0, 0), {("T1", 0): 400}), "AR-02": ((0, 0, 1), {("T2", 2): 400})})
    assert "SPLIT_ACROSS_POSITIONS" in codes(p, split)


@pytest.mark.parametrize(
    ("flags", "work", "extra", "code"),
    [
        ((1, 0), {("T1", 0): 401}, {}, "OVER_CAPACITY"),
        ((1, 0), {("T1", 0): 399}, {}, "EFFORT_MISMATCH"),
        ((0, 1), {("T1", 0): 400}, {}, "WORK_WITHOUT_COMMITMENT"),
        ((1, 0), {("T1", 0): 400.0}, {}, "BAD_WORK"),
        ((1, 0), {("T1", 0): 400}, {"weekly_limit_units": 100}, "CONCURRENCY_LIMIT"),
        ((1, 0), {("T1", 0): 400}, {"earliest_week": 1}, "OUTSIDE_TASK_WINDOW"),
    ],
)
def test_validator_rejects(flags, work, extra, code):
    p = problem([task(**extra)], [position("AR-01")], count=2)
    assert code in codes(p, manual(p, {"AR-01": (flags, work)}))


def test_validator_rejects_missing_row_and_excess_parallelism():
    p = problem([task(units=800, max_people=1)], [position("AR-01"), position("AR-02")], count=1)
    plan = manual(p, {pid: ((1,), {("T1", 0): 400}) for pid in ("AR-01", "AR-02")})
    assert "PARALLELISM_LIMIT" in codes(p, plan)
    assert codes(p, replace(plan, positions=plan.positions[:1])) == {"ROWS_MISMATCH"}


def test_finish_after_keeps_task_running_until_the_named_task_ends():
    long = task("T1", role="builder", units=800, max_people=1, earliest_week=2)
    short = task("T2", role="tester", units=400, finish_after=("T1",))
    p = problem([long, short], [position("BU-01", role="builder"), position("TE-01", role="tester")], count=5)
    schedule = solved(p)
    weeks_of = {t: {w for r in schedule.positions for (name, w) in r.work if name == t} for t in ("T1", "T2")}
    assert max(weeks_of["T2"]) >= max(weeks_of["T1"]) == 3
    early = manual(
        p, {"BU-01": ((0, 0, 1, 1, 0), {("T1", 2): 400, ("T1", 3): 400}), "TE-01": ((1, 0, 0, 0, 0), {("T2", 0): 400})}
    )
    assert "FINISHES_TOO_EARLY" in codes(p, early)


def test_finish_after_must_name_another_known_task():
    from pydantic import ValidationError

    from engines.estimation import WorkBreakdownSpec

    def spec(finish_after):
        item = {
            "id": "WBS-001",
            "phase": "p",
            "tower": "t",
            "project_code": "X",
            "description": "d",
            "role": "r",
            "benchmark": "BM-001",
            "quantity": 1,
            "depends_on": [],
            "max_people": 1,
            "deliverable": "d",
            "acceptance": "a",
            "weekly_limit_unit": None,
            "cutover": False,
            "finish_after": finish_after,
        }
        return WorkBreakdownSpec.model_validate(
            {"engagement_id": "e", "retained_roles": [], "position_pool": {"r": 1}, "tasks": [item]}
        )

    assert spec([]).tasks[0].finish_after == ()
    for bad in (["WBS-999"], ["WBS-001"]):
        with pytest.raises(ValidationError, match="finish_after"):
            spec(bad)
