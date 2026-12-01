# Release 0.1 validation

Run on 2026-12-01, Windows 11, Python 3.13.14, with `pwsh scripts/validate.ps1`. Self-tested by the implementer; no independent review or human release approval.

| Gate | Status | Detail |
|---|---|---|
| Lint (ruff 0.17.6) | PASS | After fixing import order and one long line, and marking one false positive (`PASS` enum flagged as a password) |
| Unit tests (pytest 9.2.0) | PASS | 73 passed, 0 failed, 0 skipped reported |
| Workspace validation | PASS | 5 schemas, 5 registries and routing files, synthetic engagement |
| Secret scan (detect-secrets 1.5.0) | PASS | 60 baseline findings, each confirmed to be a commit SHA or content hash |
| Dependency audit (pip-audit 2.10.1) | PASS | No known vulnerabilities found in the lock file |
| Dependency inventory | PASS | [sbom.cdx.json](sbom.cdx.json), 45 components |
| Scenario 22: invalid schema, missing evidence, cross-client access | PASS, partial scope | Application layer only; no OS isolation |
| Scenarios 1 to 21 and 23 | NOT RUN | Their engines do not exist (invalid-date part of 23 is covered) |
| Permission rule behaviour | NOT RUN | Only the Playwright MCP deny was observed |
| Setup from a clean clone | NOT RUN | No commit exists yet |
| Workbook, presentation and document gates | NOT APPLICABLE | Nothing is generated in 0.1 |
| End-to-end synthetic scenarios | NOT RUN | Later releases |

Elapsed time and model usage were not measured.
