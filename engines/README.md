# engines

Deterministic code. AI proposes; these modules calculate, schedule and validate.

| Module | Role |
|---|---|
| `model`, `storage` | Canonical model and the hash-chained `EngagementStore` (the only writer of canonical data) |
| `staffing`, `scheduling` | Staffing hard constraints and the CP-SAT scheduler |
| `estimation`, `commercial` | WBS, effort, cost, margin, scenarios |
| `excel`, `rl`, `deck` | Workbook, resource-loading and PowerPoint builders |
| `validation` | Schema and registry checks |
| `workbench` | Local web app, command-line verbs, bid pack, review, hub data |
| `pipeline.py` | `prepare`, `estimate`, `import`, `verify`, `rl`, `deck` |
