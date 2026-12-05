# tests

- `unit/`: fast tests (CI runs these without the three solver-heavy modules).
- `integration/`: end-to-end round trips.
- `evals/`: workbench evals E01 to E13 (`python scripts/run_workbench_evals.py [--live]`).

Run everything with `pwsh scripts/validate.ps1`. Solver tests are time-limited and fail under CPU load.
