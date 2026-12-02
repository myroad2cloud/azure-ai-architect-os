# 05 Estimation and scheduling

Code: `engines/estimation/`, `engines/scheduling/`.

## Effort

Hours = quantity x benchmark hours x blended complexity factor (only where the benchmark says complexity applies). The factor is the share-weighted mix and is applied once. Overheads inside a benchmark's `includes` text are not added again. The productivity factor reduces capacity, never effort. Base, adjusted and PERT formulas are in `effort.py`; the demo uses benchmarks only. Nothing is calculated unless the assumptions are confirmed.

## Scheduling model

CP-SAT. Time slot: one week from Monday. Work unit: 0.1 productive hour.

Hard constraints: binary weekly commitment with at most one start; split rule (positions with the same role, tower and skills share a common week); role qualification; weekly capacity after holidays; every task fully worked; a successor starts only after the predecessor's last week; an optional finish-after rule keeps a task running until its named tasks have ended; people-per-task and weekly migration limits; change freeze for cutover tasks; availability; minimum committed days; retained roles cover the whole programme; horizon.

Objectives, in order: committed cost, then peak headcount. Idle time follows from cost. Task switching, delivery risk and throughput are **not** optimised.

## Status

`optimal` only when the solver proves both stages. Otherwise `feasible-not-proven-optimal`, with objective, bound and gap. `infeasible` comes from a capacity pre-check or a solver proof and lists blockers and alternatives. `unknown` means no solution within the limits; `invalid` means a model error. Constraints are never relaxed.

Interchangeable candidate positions are ordered by start week to cut symmetry. Default limit: 300 deterministic seconds per stage. More time lowers cost but the lower bound is weak, so a proof is not expected. The pipeline warns when the delay scenario, which only restricts the baseline, is cheaper than it.

Seed, workers and deterministic limits are recorded. A wall-clock limit also applies, so a slower machine may return a different feasible plan.

## Independent validation

`validator.py` rechecks rows, split rule, qualification, capacity, effort, dependencies, windows, freezes, limits, availability, minimum days, retained coverage and named-person overlap without using the model. Unnamed positions and missing availability data are reported as unverified.

## Limits of the weekly model

Mobilisation and demobilisation fall on week boundaries. Dependencies cannot hand over within a week. Leave is supported by the capacity function but not scheduled. One tower and skill set per role. No preemption flag: any task may pause between weeks.
