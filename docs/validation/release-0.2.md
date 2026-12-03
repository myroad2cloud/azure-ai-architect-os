# Release 0.2 validation (core scope)

Run on 2026-12-01, Windows 11, Python 3.13.14, OR-Tools 9.15.6755, desktop Excel 16.0. Self-tested by the implementer; no independent review and no human release or commercial approval. All data and rates are made up.

| Gate | Status | Detail |
|---|---|---|
| Lint, unit and integration tests | PASS | 187 tests when this report was written; 287 passed and 1 live check skipped on 2026-12-03 (see release-0.3.md) |
| Workspace, secret scan, dependency audit | PASS | Secret baseline findings are commit IDs or content hashes |
| Scenarios 1 to 19 and 23 | PASS | Test fixtures. Scenario 16 uses a simulated unproven solver result |
| Scenario 22 | PASS, partial scope | Application layer only |
| Scenarios 20, 21 | NOT RUN | Releases 0.3 and 0.4 |
| Synthetic staffing and commercial workbook | PASS | Excel recalculation reconciled with the engine; no formula errors |
| Import of an Excel-saved workbook | PASS | Unchanged file imports nothing; an edit made in Excel was accepted (read only, no version created) |
| Resource loading workbook | PASS, partial scope | Excel recalculation reconciled with the engine (seven checks pass, weekly FTE equal); rendered through LibreOffice and the RL and scope sheets inspected. Role labels and levels accepted for the demo (APR-012). No comparison against a real RL by the owner |
| Solution deck (release 0.4 scope, demo only) | PASS, partial scope | 27 slides built from the stored estimate; a test compares its text with the estimate; every slide rendered through LibreOffice and inspected. Not opened in PowerPoint. Owner review pending |
| Workbook visual check | PARTIAL | Rendered through LibreOffice; summary and staffing pages inspected. Not every sheet reviewed |
| LibreOffice formula cross-check | NOT RUN | |
| Setup from a clean machine | NOT RUN | An estimate ran from a clean copy of the files using the existing environment |
| Website | PASS | Local preview at 1280 and 375 pixels, no console errors, no page-level horizontal overflow. The redesign was not yet published at the time of this run. The later figure and chart update is checked locally only |
| Proven optimal schedule | NOT MET | See below |

## Current demo estimate (version 2, fuller work list, APR-009)

Eight network, security, testing and handover items and two more full-time oversight positions were added. By 2 July 2027 the capacity pre-check reported infeasible (hypercare could not start before week 27 of 26), so the end date is 1 October 2027. Solver changes after the first fuller run: programme testing must now finish no earlier than the migrations (`finish_after`), candidate positions are ordered by start week, and the default limit is 300 deterministic seconds per stage. The figures below come from a run with 900 seconds (`--time-limit 900`, about one hour with all scenarios).

| Measure | Value |
|---|---|
| Status | feasible-not-proven-optimal; cost gap 13.0%, peak gap 50% |
| Positions assigned, peak weekly headcount, weeks | 51, 30, 39 |
| Committed person-days | 2,931 |
| Productive, assigned, unused hours | 18,758.4, 14,755.0, 4,003.4 |
| Unused hours in the three full-time oversight positions | 3,248.0 |
| Delivery cost, contingency, total (USD) | 1,441,180.00, 144,118.00, 1,585,298.00 |
| Fixed price at 30% target margin (USD) | 2,264,711.43 |
| Time-and-materials margin | 29.1% |
| Rates +5% | total 1,664,562.90 (same plan repriced); time-and-materials margin 25.5% |
| Productivity 0.70 | total 1,716,968.00; 53 positions, peak 30 |
| Landing zone four weeks late | infeasible: hypercare could not finish by week 39 (earliest start week 40) |
| Scope +10% | total 1,638,912.00; 50 positions, peak 28 |
| Testing weeks, migration weeks | 20 to 36, 24 to 36 |
| Excel recalculation and reconciliation | PASS |
| Import of the unchanged recalculated workbook | PASS: nothing imported |
| Workbook visual check | NOT RUN for this estimate |

Effect of search time on the same inputs: total USD 1,610,103.00 at 300 seconds and 1,585,298.00 at 900 (1.5% lower), with the lower bound unchanged at about USD 125.4M delivery cost. The true optimum is unknown and the bound is too weak to prove it. Earlier runs are kept in `outputs/internal/earlier/` (not in Git).

**Reading the delay result.** The cheaper plan has no float: design ends in week 14, the landing zone in week 19 and hypercare in the last week, so a four-week slip cannot fit. In the 300-second run the delayed case was USD 24,761 cheaper than the baseline, which proved that baseline was not the cheapest. The pipeline now warns whenever that happens; it did not in the 900-second run. That is not evidence the baseline is cheapest. Scenario differences still mix real effects with solver quality (B14).

## Earlier estimate (partial work list, six months, superseded)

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

The three infeasible scenarios shared one cause: the baseline already ended in the final week. The work breakdown was incomplete.

## Defects found and fixed

| Defect | Regression test |
|---|---|
| Scenario values changed type when reloaded, so every workbook import was rejected | `tests/integration/test_estimate_roundtrip.py` |
| An artifact record outside `outputs/` would have blocked estimates in a fresh clone | `test_estimate_writes_only_inside_the_ignored_output_folder` |
| After a work list change, a new estimate was refused because the old one used the same file name | `test_changed_inputs_give_a_second_estimate_without_overwriting` |
| With the new dependencies, the delay scenario would have delayed migrations instead of everything waiting for the landing zone | No dedicated test |
| Programme testing could finish before the migrations it covers | `test_finish_after_keeps_task_running_until_the_named_task_ends` |
