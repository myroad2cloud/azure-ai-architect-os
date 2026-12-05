# Workbench baseline map

Date: 2026-12-03. Checkout: `cc5e453` plus uncommitted work (resource loading workbook, solution deck, website audit fixes). Read-only inspection; no application code written yet.
Baseline result: `pwsh scripts/validate.ps1` gave lint PASS, tests PASS (197 passed), workspace PASS, secrets PASS (0 unreviewed, 62 reviewed), dependency-audit PASS. There are no baseline failures. Regressions introduced by workbench work will be reported against this line.

## Capability map

| Capability | Entry point and files | Existing tests | Reuse or gap |
|---|---|---|---|
| CLI | `python -m engines.pipeline prepare, estimate, import, verify, rl, verify-rl, deck` in `engines/pipeline.py`. The routing commands (`/presales`, `/architect`, `/estimate`, `/create-ppt`, `/create-doc`) in `config/workflows/routing.yaml` are all `proposed` | `tests/integration/test_estimate_roundtrip.py` | Reuse unchanged. No chat, UI or `/presales` exists |
| Engagement storage | `engines/storage/store.py` `EngagementStore`: `initialise`, `commit`, `load_current`, `recover`, `resolve` (path guard), `approval_is_current`. Immutable numbered JSON versions, manifest, SHA-256 chain | `tests/unit/test_storage.py`: chaining, no overwrite, interrupted write, tamper, other-client data, junctions, unsafe paths | Reuse. Gap: no register for uploaded sources, claim reviews, exports or jobs |
| Canonical model | `engines/model/records.py` (Requirement, Clarification, Assumption, Risk, Approval, Evidence, Artifact, ValidationResult, CommercialInputs, CanonicalVersion); `config/schemas/*.json` | `tests/unit/test_model.py` | Reuse and extend. Gap: no Source, Option, Decision, Control, Deliverable, WorkPackage, Gate, ClaimReview, OutputManifest or traceability links. Work breakdown lives in `config/registry/synthetic-wbs.yaml`, not in the canonical record |
| Intake and requirements | None. Backlog B09 (RFP compliance, traceability) is open | None | Build. Provenance fields exist on `Requirement`/`Evidence` and can carry page, range and slide locators |
| Research and Microsoft claims | None. No MCP client, no claim record | None | Build. Needs approval: MCP connection and external data transfer |
| Solution pack | `config/registry/synthetic-wbs.yaml` (17 tasks), `config/registry/illustrative-assumptions.yaml` (status `confirmed` for the demo only), `engines/estimation/{wbs,effort}.py` | `tests/unit/test_commercial.py::test_estimation_formulas` | Reuse the engines. Gap: no pack versioning, per-engagement editable snapshot, discovery prompts, RACI, or CAF and Well-Architected mapping |
| Scheduling | `engines/scheduling/{problem,solver,validator}.py`. CP-SAT with a capacity pre-check. Statuses: `optimal`, `feasible-not-proven-optimal`, `infeasible` (proof: pre-check or solver), `unknown`, `invalid` | `tests/unit/test_scheduling.py`, `test_staffing.py` | Reuse. Gap: scenario runs do not store their own solver settings; only the baseline run does |
| Staffing rules | `engines/staffing/{rules,workdays}.py`. Whole positions, one block, holidays reduce capacity | `tests/unit/test_staffing.py` | Reuse. Policy: a public holiday is neither committed nor paid. Leave is supported by the library but is not a pipeline input, so a paid-holiday policy is illustration only |
| Commercial | `engines/commercial/{money,summary}.py`. Exact decimal, margin on price, contingency on delivery cost | `tests/unit/test_commercial.py`, `test_reference_estimate.py` | Reuse. Gap: no consumption, third-party or currency and price-basis fields; no unpriced-scope tracking |
| Excel | `engines/excel/{workbook,importer,reconcile}.py`. Internal workbook, formulas, controlled import, new version on edit | `tests/integration/test_estimate_roundtrip.py` | Reuse. Gap: no evidence sheet, no internal and customer profiles, no hidden-sheet or property leak scan |
| Resource loading workbook | `engines/rl/{workbook,verify}.py` (uncommitted) | Round-trip test, `test_repository.py` | Reuse as the "estimate and resource plan" base |
| Deck | `engines/deck/*` (uncommitted): theme, icons, builder, `checks.py` (layout, quality, reference-style checks) | `tests/unit/test_deck_checks.py`, round-trip test | Reuse. Gap: no customer profile, no evidence slide, no sales visual aids |
| Word, infographic | None | None | Build. DOCX needs a reader and writer; SVG can be written from templates |
| Validation and gates | `scripts/validate.ps1` (lint, tests, workspace, secrets, dependency audit), `engines/validation`, `scripts/scan_secrets.py` | All of the above | Reuse unchanged |
| Approvals | `ApprovalType`, `approval_is_current`, `docs/approvals/` (technical, APR-001 to APR-012) | `test_storage.py::test_approval_binds_to_exact_content` | Business-approval workflow and release gates are not built (B09). Bind to snapshot and audience needs extending |
| Repo-level hooks | `.claude/settings.json`: PostToolUse and Stop hooks calling `scripts/hooks/deck_guard.py` (deck checks) | `tests/unit/test_deck_checks.py` | Extend only for schema drift and the internal-fixture-in-public-demo check |
| Website | `site/`, `docs/wiki/`, Pages workflow | `tests/unit/test_publishing.py`, `test_reference_estimate.py` | Public demo must stay synthetic. Needs a public-export leak test |
| Web UI | None | None | Build |

## Installed dependencies (hash-locked)
pydantic, jsonschema, PyYAML, ortools, XlsxWriter, openpyxl, python-pptx (with lxml and Pillow). Dev: pytest, ruff, pip-audit, detect-secrets.

Missing for the request: PDF text extraction, DOCX read and write. Not needed as new packages: the web UI and the Microsoft Learn MCP client can use the standard library (an HTTP server, `urllib`, JSON-RPC over HTTP). DOCX can be read with `zipfile` and `lxml`, which are present, but a writer for an editable proposal is far less work with `python-docx`.

## Rules that constrain this build
- `docs/approvals`/specification 10: installers, executable hooks, MCP connections, external models or data transfer, remote Git, publication and release need explicit authorisation. A dependency goes candidate, reviewed, approved, pinned, installed.
- APR-001 and `SECURITY.md`: synthetic data only; there is no enforced security boundary between engagements. The workbench can be built and tested on synthetic engagements, but real customer documents must not be used until isolation controls exist and are approved.
- `CLAUDE.md`: work one approved release at a time and stop at its approval checkpoint. Release 0.2 is awaiting owner review.
- Staffing hard constraints and the "never relax to lower an estimate" rule apply unchanged.
