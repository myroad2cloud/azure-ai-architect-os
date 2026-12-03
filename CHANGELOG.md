# Changelog

## 0.3.0 Workbench (slices 1 to 5; APR-013, APR-014, APR-015)

- APR-015 follow-on: reviewer checklist and unsigned approval request (`engines/workbench/review.py`, routes `/review/checklist`, `/review/request`, `/review/file/<name>`), human review attestation for claim and guidance reviews, stricter approval binding (snapshot hash, audience, engagement, signed approver, date on or after the snapshot, not a request file), Review and Research screen controls, acceptance evaluation E13. The app never records an approval; `attested` through the API is not identity proof.

- Local web application `python -m engines.workbench serve`: engagement home, intake (chat and uploads, provenance, review queue, conflicts, material questions), design (drivers, decisions, scope, gaps, traceability), estimate (existing engines, hooks, consumption lines, cost-line inspector).
- Solution pack `azure-landing-zone-migration` 1.0.0, copied into each engagement as an editable snapshot; the estimator reads an engagement's own snapshot when it has one.
- Scenario rows now store their own solver run metadata and method.
- Application lifecycle hooks (upload, extraction, estimate, material edit) and a repository hook for schema drift and internal content in the public demo.
- Added python-docx 1.2.0 and pypdf 7.2.0 (APR-013). Learn MCP connected to Claude Code locally; the in-app research client is not built (slice 3).
- Slice 3: read-only Microsoft Learn MCP adapter (search then fetch, tools discovered at runtime), query sanitiser, claim review records (verdict, applicability, evidence with section and retrieval date, disposition, reviewer kind), guidance mapping evidence, hooks before and after MCP calls.
- Slice 4: saved snapshots, readiness for issue, bid pack of five outputs (Word, Excel, PowerPoint, SVG infographic, sales visual PowerPoint) for internal and customer audiences with an explicit customer allowlist, a leak scan, withheld failed files, manifest and ZIP, hooks before and after export.
- Slice 5: acceptance evaluations E01 to E12 (`tests/evals`, `scripts/run_workbench_evals.py`), a live Learn check run separately, a scripted journey (`engines/workbench/journey.py`).
- Quantities that describe a subset (pilot, wave, batch, phase, "of which") are labelled `subset`, kept with their source, and kept out of drivers, driver suggestions and quantity conflicts; unclear cases are flagged `ambiguous` for the architect (found in the browser run: "a pilot wave of 20 virtual machines" conflicted with 500).
- Rules extraction now reads "requires" as an obligation (the gold-labelled brief exposed the miss) and matches product names as whole words.
- Not built: OCR, model extraction, in-app approval workflow (approvals are records outside the app), multi-user hosting.

## 0.2.0 (in progress)

- Work breakdown, weekly CP-SAT scheduler, independent validator, costs, margins and scenarios (APR-007).
- Excel workbook, recalculation, reconciliation and controlled import; schema 0.2.0.
- Network, security, testing and handover work and two oversight positions; end date 2027-10-01 (APR-009).
- Estimate file names include a hash of the input files, so changed inputs give a new estimate.
- Resource loading workbook in the supplied template layout, with verification (APR-011).
- Solution deck for the synthetic demo, built from the stored estimate; python-pptx 1.0.2 added with lxml and Pillow (APR-011, APR-012).
- Finish-after rule for tasks that run alongside others, symmetry breaking between candidate positions, 300-second default solver limit, and a warning when a restricted scenario is cheaper than the baseline.
- Overview graphic and redesigned website.
- Website after the expert audit of 2026-12-03: hero headline "Azure pre-sales estimates you can trace"; scenario table shows method, solver status and gap; the landing-zone case is labelled with what was established (capacity pre-check on the scenario as defined, dependent work from week 24); scenario caveat explains separate time-limited runs; worked cost trace; scroll regions are keyboard-focusable; stale output path fixed.
- Reference estimate test pins the engine's holiday policy (a public holiday is not paid), treats the paid-holiday column as an illustration, and checks the page's worked example against engine output.
- Deck style from the owner's reference decks, deck layout checks and hooks (`engines/deck/checks.py`, `scripts/hooks/deck_guard.py`).

- Added ortools, XlsxWriter and openpyxl (APR-005).
- Staffing validator, block capacity, headcount and capacity lower bound.
- Illustrative USD assumptions, proposed and unconfirmed.
- Website (`site/`), wiki source (`docs/wiki/`) and GitHub Pages workflow.
- First public push; private source brief removed from history (APR-006).

## 0.1.0 (2026-12-01)

- Phase 0 decision package and evidence.
- Core canonical records, JSON Schemas and engagement storage.
- Registries, routing definition and synthetic workspace.
- Project permission settings and validation script.
