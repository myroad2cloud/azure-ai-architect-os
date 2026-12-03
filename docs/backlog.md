# Backlog

The project owner approves; Claude Code implements. Status as of 2026-12-01.

| ID | Priority | Item | Depends on | Main risk | Status | Acceptance |
|---|---|---|---|---|---|---|
| B01 | P0 | Foundation, instructions, project settings | APR-001 | Weak Windows controls | Done; settings mostly untested | Limits documented |
| B02 | P0 | Core schemas, storage, synthetic workspace | B01 | Over-modelling | Done | Tests pass |
| B03 | P0 | Registries from Phase 0 | B01 | Goes stale | Done | Schema valid |
| B04 | P0 | Behaviour test of permission rules in a fresh session | B01 | Rules not matching | Open | Denied actions are refused |
| B05 | P1 | Specifications 05, 06, 07, 08; approve rounding, calendar and rate inputs | Owner input | Missing policy | Done: 05 to 08; values made up (APR-007) | Owner approval |
| B06 | P1 | Work and people schemas, calendars, staffing validator | B05 | Continuity edge cases | Done | Tests 1 to 7, 10, 11, 13, 14 |
| B07 | P1 | CP-SAT scheduler and independent validator | B06 | Solver complexity | Done; gap about 10% on demo | Tests 8, 9, 12, 15 to 17 |
| B08 | P1 | Commercial engine and Excel round trip | B07 | Reconciliation | Done for internal workbook | Tests 18, 19, 23 |
| B09 | P2 | RFP compliance, traceability, approvals, state transitions | B08 | Extraction accuracy | Open | Tests 20, 22 |
| B10 | P2 | Deck and documents with render checks | B09 | Visual quality | Open | Test 21, render evidence |
| B11 | P3 | Isolation, installer, rollback, health check, SBOM | B10 | Platform support | Open | All mandatory gates |
| B12 | P3 | Specifications 03, 04, 12 (09 written) | Their release | Drift | Open | Reviewed with release |
| B13 | P1 | Complete the demo work breakdown (network, security, test, oversight, transition) | B07 | Optimistic totals | Added (APR-009); testing finishes with migration; order awaits review | Owner review |
| B14 | P1 | Improve solver proof and daily mobilisation | B07 | Runtime | Partly done: symmetry breaking, longer default limit, warning. Bound still weak | Gap target agreed |
| B16 | P1 | Resource loading workbook in the owner's template format | B08 | Format drift | Built for the synthetic demo (APR-011); awaits owner review | Owner review |
| B17 | P1 | Solution deck in the owner's reference style (release 0.4) | B16 | Visual quality | Built for the synthetic demo (APR-012); awaits owner review | Render checks, owner review |
| B15 | P1 | Owner decision on the cost of the split rule | B07 | Cost and peak | Open | Recorded decision |
| B18 | P1 | Azure pre-sales workbench: slices 1 and 2 (intake, design, estimate) | B09, B16 | Scope growth, rules-only extraction | Built for the synthetic demo (APR-013); awaits owner review | docs/workbench/README.md, tests/unit/test_workbench_*.py |
| B19 | P1 | Workbench slices 3 to 5: Learn research and claim review, bid pack export, acceptance evaluations | B18 | External data transfer, internal-field leakage | Built for the synthetic demo (APR-014); awaits owner review | E01 to E12, scripts/run_workbench_evals.py |
