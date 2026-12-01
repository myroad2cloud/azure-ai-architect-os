# Release 0.2 validation (core scope)

Run on 2026-12-01, Windows 11, Python 3.13.14, OR-Tools 9.15.6755, desktop Excel 16.0. Self-tested by the implementer; no independent review and no human release or commercial approval. All data and rates are made up.

| Gate | Status | Detail |
|---|---|---|
| Lint, unit and integration tests | PASS | 179 tests |
| Workspace, secret scan, dependency audit | PASS | Secret baseline findings are commit IDs or content hashes |
| Scenarios 1 to 19 and 23 | PASS | Test fixtures. Scenario 16 uses a simulated unproven solver result |
| Scenario 22 | PASS, partial scope | Application layer only |
| Scenarios 20, 21 | NOT RUN | Releases 0.3 and 0.4 |
| Synthetic staffing and commercial workbook | PASS | Excel recalculation reconciled with the engine; no formula errors |
| Import of an Excel-saved workbook | PASS | Unchanged file imports nothing; an edit made in Excel was accepted (read only, no version created) |
| Workbook visual check | PARTIAL | Rendered through LibreOffice; summary and staffing pages inspected. Not every sheet reviewed |
| LibreOffice formula cross-check | NOT RUN | |
| Setup from a clean machine | NOT RUN | An estimate ran from a clean copy of the files using the existing environment |
| Website | PASS | Local preview at 1280 and 375 pixels, no console errors, no page-level horizontal overflow. The redesign was not yet published at the time of this run |
| Proven optimal schedule | NOT MET | See below |

## Demo estimate (version 2)

| Measure | Value |
|---|---|
| Status | feasible-not-proven-optimal; cost gap 10.2%, peak gap 30% |
| Positions assigned, peak weekly headcount | 49, 33 |
| Committed person-days | 2,423 |
| Productive, assigned, unused hours | 15,507.2, 12,675.0, 2,832.2 |
| Delivery cost, contingency, total (USD) | 911,370.00, 91,137.00, 1,002,507.00 |
| Fixed price at 30% target margin (USD) | 1,432,152.86 |
| Time-and-materials margin | 30.1% |
| Rates +5% | total 1,052,632.35 (same plan repriced) |
| Productivity 0.70, four-week delay, scope +10% | infeasible within the deadline: capacity pre-check on hypercare |

The three infeasible scenarios share one cause: the baseline already ends in the final week. The work breakdown is incomplete, so these totals are not a realistic estimate.

## Defects found and fixed

| Defect | Regression test |
|---|---|
| Scenario values changed type when reloaded, so every workbook import was rejected | `tests/integration/test_estimate_roundtrip.py` |
| An artifact record outside `outputs/` would have blocked estimates in a fresh clone | `test_estimate_writes_only_inside_the_ignored_output_folder` |
