# 13 Acceptance tests

Never report an unexecuted test as passed. Results: [release 0.1](../docs/validation/release-0.1.md), [release 0.2](../docs/validation/release-0.2.md).

## Release 0.1 gates

| Gate | How |
|---|---|
| Schema validation operational | `tests/unit/test_model.py`, `test_repository.py` |
| Safe versioned storage | `tests/unit/test_storage.py` |
| No unauthorised installation | Registry test; project virtual environment only |
| Lint, secret scan, dependency audit | `scripts/validate.ps1` |
| Limitations documented | `docs/limitations.md` |

## Mandatory regression scenarios

| # | Scenario | Release |
|---|---|---|
| 1 to 8, 10, 17 | Binary, continuity, rows, lower bound, calendar, headcount | 0.2: implemented in `tests/unit/test_staffing.py` |
| 9, 11 to 16 | Retention cost, qualification, availability, dependencies, solver status | 0.2: implemented in `tests/unit/test_scheduling.py` |
| 18 | Rates, duration and revenue reconcile | 0.2: implemented in `tests/unit/test_commercial.py` |
| 19 | Excel import creates a new version | 0.2: implemented in `tests/integration/test_estimate_roundtrip.py` |
| 20 | Rate change invalidates deck and approval | 0.3 / 0.4 |
| 21 | Customer export leaks no internal figures | 0.4 |
| 22 | Invalid schema, missing evidence, cross-client access rejected | **0.1 partial**: application layer only |
| 23 | Zero capacity or revenue, invalid margin or dates | 0.2: implemented (commercial, staffing and model tests) |

Full wording of each scenario: private source brief section 17. The continuity-loophole case from specification 01 is covered by the staffing tests. Add a regression test for every defect found.
