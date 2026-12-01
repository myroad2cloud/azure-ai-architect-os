# 13 Acceptance tests

Never report an unexecuted test as passed. Current results: [docs/validation/release-0.1.md](../docs/validation/release-0.1.md).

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
| 1 to 17 | Staffing, calendar, scheduling and solver status | 0.2 |
| 18 | Rates, duration and revenue reconcile | 0.2 |
| 19 | Excel import creates a new version | 0.2 |
| 20 | Rate change invalidates deck and approval | 0.3 / 0.4 |
| 21 | Customer export leaks no internal figures | 0.4 |
| 22 | Invalid schema, missing evidence, cross-client access rejected | **0.1 partial**: application layer only |
| 23 | Zero capacity or revenue, invalid margin or dates | 0.2 (invalid dates covered in 0.1) |

Wording of each scenario: master prompt section 17. Add the continuity-loophole case from specification 01 to 0.2. Add a regression test for every defect found.
