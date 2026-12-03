"""CP-SAT scheduling model. See specifications/05-estimation-engine.md."""

from collections import defaultdict
from dataclasses import dataclass
from itertools import pairwise

import ortools
from ortools.sat.python import cp_model

from engines.scheduling.model import Schedule, ScheduledPosition, SchedulingProblem


@dataclass(frozen=True)
class SolverSettings:
    seed: int = 7
    workers: int = 8
    deterministic_time_per_stage: float = 60.0
    wall_time_per_stage: float = 120.0


def diagnose(problem: SchedulingProblem) -> list[str]:
    """Necessary conditions that fail on their own. An empty list does not prove feasibility."""
    blockers: list[str] = []
    earliest_finish: dict[str, int] = {}
    pending = list(problem.tasks)
    while pending:
        task = next(t for t in pending if all(d in earliest_finish for d in (*t.depends_on, *t.finish_after)))
        pending.remove(task)
        start = max([task.earliest_week, *(earliest_finish[d] + 1 for d in task.depends_on)])
        people = sum(p.position.role == task.role for p in problem.positions)
        remaining, week = task.units, start
        last = len(problem.weeks) - 1 if task.latest_week is None else task.latest_week
        while remaining > 0 and week <= last:
            slot = problem.weeks[week]
            if not task.cutover or slot.cutover_allowed:
                supply = min(task.max_people, people) * slot.capacity_units
                if task.weekly_limit_units is not None:
                    supply = min(supply, task.weekly_limit_units)
                remaining -= supply
            week += 1
        if remaining > 0:
            blockers.append(
                f"{task.id} cannot finish by week {last + 1}: {remaining / 10:.1f} hours remain even at full "
                f"parallelism, starting no earlier than week {start + 1}"
            )
        earliest_finish[task.id] = max(week - 1, start, *(earliest_finish[f] for f in task.finish_after))
    return blockers


ALTERNATIVES = (
    "extend the target end date",
    "reduce or re-phase scope",
    "raise parallelism or weekly migration limits only with delivery approval",
    "add candidate positions where capacity, not a limit, is binding",
)


def solve(problem: SchedulingProblem, settings: SolverSettings | None = None) -> Schedule:
    settings = settings or SolverSettings()
    weeks = range(len(problem.weeks))
    report: dict = {
        "solver": f"OR-Tools CP-SAT {ortools.__version__}",
        "seed": settings.seed,
        "workers": settings.workers,
        "deterministic_time_per_stage": settings.deterministic_time_per_stage,
        "wall_time_per_stage_seconds": settings.wall_time_per_stage,
        "stages": [],
    }

    early = diagnose(problem)
    if early:
        return Schedule(
            "infeasible",
            report={**report, "proof": "capacity pre-check"},
            blockers=(*early, *(f"alternative: {a}" for a in ALTERNATIVES)),
        )

    model = cp_model.CpModel()
    x = [[model.new_bool_var(f"x_{p}_{w}") for w in weeks] for p in range(len(problem.positions))]
    used = [model.new_bool_var(f"used_{p}") for p in range(len(problem.positions))]
    active_week = [model.new_bool_var(f"programme_{w}") for w in weeks]
    for w in weeks[1:]:
        model.add_implication(active_week[w], active_week[w - 1])

    entry = [model.new_int_var(0, len(problem.weeks), f"entry_{p}") for p in range(len(problem.positions))]
    for p, item in enumerate(problem.positions):
        starts = [model.new_bool_var(f"start_{p}_{w}") for w in weeks]
        # First committed week; the horizon for an unused position, so unused candidates sort last.
        model.add(entry[p] == sum(w * starts[w] for w in weeks) + len(problem.weeks) * used[p].negated())
        for w in weeks:
            previous = x[p][w - 1] if w else 0
            model.add(starts[w] >= x[p][w] - previous)
            model.add_implication(x[p][w], used[p])
            model.add_implication(x[p][w], active_week[w])
            last = len(problem.weeks) - 1 if item.available_to is None else item.available_to
            if not item.available_from <= w <= last:
                model.add(x[p][w] == 0)
        model.add(sum(starts) <= 1)  # one mobilisation, so one continuous block
        days = sum(problem.weeks[w].committed_days * x[p][w] for w in weeks)
        model.add(days >= problem.minimum_committed_days).only_enforce_if(used[p])
        model.add_bool_or(x[p]).only_enforce_if(used[p])
        if item.retained:
            for w in weeks:
                model.add(x[p][w] == active_week[w])

    groups: dict[tuple, list[int]] = defaultdict(list)
    for p, item in enumerate(problem.positions):
        pos = item.position
        groups[(pos.role, pos.tower, pos.skills)].append(p)
    for members in groups.values():
        # No split across positions: intervals that overlap pairwise share a week.
        common = [model.new_bool_var(f"common_{members[0]}_{w}") for w in weeks]
        model.add(sum(common) == 1)
        for p in members:
            for w in weeks:
                model.add_bool_or([x[p][w], common[w].negated(), used[p].negated()])
        # Symmetry: interchangeable candidates are used in order, and in order of mobilisation.
        for first, second in pairwise(members):
            a, b = problem.positions[first], problem.positions[second]
            if (a.available_from, a.available_to, a.retained) == (b.available_from, b.available_to, b.retained):
                model.add_implication(used[second], used[first])
                model.add(entry[first] <= entry[second])

    y: dict[tuple[int, int, int], cp_model.IntVar] = {}
    started, closed = {}, {}
    for k, task in enumerate(problem.tasks):
        for w in weeks:
            started[k, w] = model.new_bool_var(f"started_{k}_{w}")
            closed[k, w] = model.new_bool_var(f"closed_{k}_{w}")
        for w in weeks[1:]:
            model.add_implication(started[k, w - 1], started[k, w])
            model.add_implication(closed[k, w - 1], closed[k, w])
        last = len(problem.weeks) - 1 if task.latest_week is None else task.latest_week
        qualified = [p for p, item in enumerate(problem.positions) if item.position.role == task.role]
        for w in weeks:
            slot = problem.weeks[w]
            open_week = task.earliest_week <= w <= last and (slot.cutover_allowed or not task.cutover)
            helpers = []
            for p in qualified:
                if not open_week or slot.capacity_units == 0:
                    continue
                y[p, k, w] = model.new_int_var(0, slot.capacity_units, f"y_{p}_{k}_{w}")
                helping = model.new_bool_var(f"help_{p}_{k}_{w}")
                helpers.append(helping)
                model.add(y[p, k, w] <= slot.capacity_units * helping)
                model.add_implication(helping, x[p][w])
                model.add_implication(helping, started[k, w])
                if w:
                    model.add_implication(helping, closed[k, w - 1].negated())
            model.add(sum(helpers) <= task.max_people)
            if task.weekly_limit_units is not None:
                model.add(sum(y[p, k, w] for p in qualified if (p, k, w) in y) <= task.weekly_limit_units)
        model.add(sum(v for (_, tk, _), v in y.items() if tk == k) == task.units)

    index = {t.id: k for k, t in enumerate(problem.tasks)}
    # Finish-after: if the successor has no work after week w, neither may its named tasks.
    later: dict[tuple[int, int], cp_model.IntVar] = {}

    def worked_after(owner: int, w: int):
        if (owner, w) not in later:
            flag = model.new_bool_var(f"later_{owner}_{w}")
            terms = [v for (_, tk, ww), v in y.items() if tk == owner and ww > w]
            model.add(sum(terms) >= 1).only_enforce_if(flag)
            model.add(sum(terms) == 0).only_enforce_if(flag.negated())
            later[owner, w] = flag
        return later[owner, w]

    for k, task in enumerate(problem.tasks):
        for other in task.finish_after:
            for w in weeks[:-1]:
                model.add_implication(worked_after(index[other], w), worked_after(k, w))
    for k, task in enumerate(problem.tasks):
        for needed in task.depends_on:
            model.add(started[k, 0] == 0)
            for w in weeks[1:]:
                model.add_implication(started[k, w], closed[index[needed], w - 1])

    for p in range(len(problem.positions)):
        for w in weeks:
            terms = [v for (pp, _, ww), v in y.items() if pp == p and ww == w]
            if terms:
                model.add(sum(terms) <= problem.weeks[w].capacity_units * x[p][w])

    # Redundant bound that speeds up proof: each role needs enough committed weeks for its work.
    for role in {t.role for t in problem.tasks}:
        need = sum(t.units for t in problem.tasks if t.role == role)
        model.add(
            sum(
                problem.weeks[w].capacity_units * x[p][w]
                for p, item in enumerate(problem.positions)
                if item.position.role == role
                for w in weeks
            )
            >= need
        )

    cost = sum(
        item.day_rate_cents * problem.weeks[w].committed_days * x[p][w]
        for p, item in enumerate(problem.positions)
        for w in weeks
    )
    peak = model.new_int_var(0, len(problem.positions), "peak")
    for w in weeks:
        model.add(peak >= sum(x[p][w] for p in range(len(problem.positions))))

    solver = cp_model.CpSolver()
    solver.parameters.random_seed = settings.seed
    solver.parameters.num_workers = settings.workers
    solver.parameters.interleave_search = True  # repeatable results with several workers
    solver.parameters.max_deterministic_time = settings.deterministic_time_per_stage
    solver.parameters.max_time_in_seconds = settings.wall_time_per_stage

    solution = None
    proven = []
    # Lexicographic: committed cost first, then peak headcount at that cost.
    for name, objective in (("committed-cost-cents", cost), ("peak-headcount", peak)):
        model.minimize(objective)
        result = solver.solve(model)
        stage = {"objective": name, "solver_status": solver.status_name(result)}
        report["stages"].append(stage)
        if result == cp_model.INFEASIBLE and solution is None:
            return Schedule(
                "infeasible",
                report={**report, "proof": "solver"},
                blockers=(
                    "No single constraint was isolated by the pre-check",
                    *(f"alternative: {a}" for a in ALTERNATIVES),
                ),
            )
        if result == cp_model.MODEL_INVALID:
            return Schedule("invalid", report=report, blockers=(model.validate(),))
        if result not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            if solution is None:
                return Schedule("unknown", report=report, blockers=("no solution found within the limits",))
            proven.append(False)
            break
        value, bound = int(solver.objective_value), solver.best_objective_bound
        stage.update(
            value=value,
            bound=bound,
            gap=0.0 if value == 0 else round((value - bound) / value, 6),
            wall_seconds=round(solver.wall_time, 2),
        )
        proven.append(result == cp_model.OPTIMAL)
        solution = tuple(
            ScheduledPosition(
                position_id=item.position.position_id,
                weeks=tuple(int(solver.value(x[p][w])) for w in weeks),
                work={
                    (problem.tasks[k].id, w): solver.value(v)
                    for (pp, k, w), v in y.items()
                    if pp == p and solver.value(v) > 0
                },
            )
            for p, item in enumerate(problem.positions)
        )
        model.add(objective <= value)
        model.clear_hints()
        for row in x:
            for var in row:
                model.add_hint(var, solver.value(var))
        for var in y.values():
            model.add_hint(var, solver.value(var))

    status = "optimal" if len(proven) == 2 and all(proven) else "feasible-not-proven-optimal"
    return Schedule(status, solution, report)
