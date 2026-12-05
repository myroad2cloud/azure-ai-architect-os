# scripts

Gates, guards and build helpers.

- `validate.ps1`: all release gates (lint, tests, workspace, secrets, dependency audit). Takes about 10 minutes; run nothing heavy beside it.
- `guard_gitignore.py`, `guard_permissions.py`, `lint_commands.py`: repository guards, also run in CI.
- `scan_secrets.py`, `recalculate.ps1`, `render_deck.ps1`: secret scan, workbook recalculation, deck rendering.
- `run_workbench_evals.py`, `build_staffing_chart.py`, `create_synthetic_demo.py`: evals and synthetic builds.
- `hooks/`: hook scripts referenced by `.claude/settings.json`.
