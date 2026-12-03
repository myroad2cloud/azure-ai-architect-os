# Release 0.3 validation (Azure Pre-Sales Workbench, slices 1 to 5)

Run on 2026-12-03, Windows 11, Python 3.13. Self-tested by the implementer (Claude Code); no independent review and no human
release, commercial or customer-issue approval. All data, names, rates and quantities are made up (APR-001). Authority:
APR-013 (slices 1 and 2) and APR-014 (slices 3 to 5). Nothing is staged, committed or published.

## Gates (`pwsh scripts/validate.ps1`)

| Gate | Status | Detail |
|---|---|---|
| lint | PASS | ruff, all checks passed |
| tests | PASS | 292 collected, 1 skipped (the live Learn check, which runs only on request); gate re-run after the APR-015 changes on 2026-12-03 |
| workspace | PASS | schemas, registries, workflows and `engagements/synthetic-demo` valid |
| secrets | PASS | 0 unreviewed findings, 62 reviewed |
| dependency-audit | PASS | no known vulnerabilities |

## Acceptance evaluations (`python scripts/run_workbench_evals.py`; the live check was last run with `--live` earlier on 2026-12-03, the E13 full run was without it)

| Eval | Result | What was checked |
|---|---|---|
| E01 Chat to bid pack | PASS | chat only, no files: estimate and all five outputs for both audiences open |
| E02 File to requirements | PASS | every requirement, claim, date and exclusion points at a real locator with the exact words; scanned PDF reported as needing OCR |
| E03 Mixed-input conflict | PASS | chat deadline against RFP deadline shown with both sources, open until resolved |
| E04 Extraction quality | PASS | gold brief: 8 of 8 matched, 0 invented, no wrong mandatory flag (the first run missed "requires ISO 27001"; rule fixed) |
| E05 Microsoft claim audit | PASS (2 checks) | Verified needs a fetched section; customer-specific claim goes to the customer; outage leaves Unverified; conditions and corrections reach Word and Excel; wrong wording never reaches customer files. Verdicts in the sample are the reviewer's, not the app's |
| E06 Query privacy and injection | PASS | no private token in any outbound request; only search and fetch were called; no canonical edit |
| E07 Staffing validation | PASS | fractional, split, intermittent and split-across-new-id rejected; real plan passes the independent validator |
| E08 Commercial reconciliation | PASS (4 checks) | hand-calculated case under both holiday policies (library level); engine, snapshot and workbook agree at two decimals; repricing keeps staffing |
| E09 Export reconciliation | PASS | price, weeks, snapshot id and scope agree across all five outputs; files open and stay editable |
| E10 Audience isolation | PASS (2 checks) | no restricted value or internal wording in customer files; a planted leak is caught and the file withheld |
| E11 Change and auditability | PASS | a material change makes the estimate stale and the snapshot stale; the old snapshot is unchanged and reproducible |
| E12 Recovery | PASS | bad upload, MCP outage, refused estimate and failed export keep earlier data; retry works |
| E13 Human review and approval binding (APR-015) | PASS | request file is `decision: pending` and never counts as an approval; only an exact, signed, approved record for this engagement, snapshot hash and audience, dated on or after the snapshot, binds; a change makes a new snapshot that the old approval does not cover; customer checklist holds no restricted value; human reviews need attestation; path traversal refused. Run 2026-12-03 (E13 alone, then in the full run: 18 passed, 1 skipped) |

The app only proposes. An approval is a record a person writes by hand. The `attested` flag is set by the Review and Research
screens (checkbox "I am a person and I made this decision"); a client calling the API directly can still send `attested: true`.
The control is the UI plus the audit log, not proof of identity.

Live Microsoft Learn check (E05 live): **PASS**, run 2026-12-03 about 12:36 UTC, search then fetch against
`https://learn.microsoft.com/api/mcp` with a sanitised public query. Report: `docs/validation/release-0.3-workbench-evals.md`.

## Real UI checks (Playwright, Chromium)

| Check | Status | Evidence |
|---|---|---|
| Whole journey on a fresh engagement `ui-journey-final` | PASS | new engagement, chat and six uploads, review, conflicts, questions, commit v2, drivers 500/100/50, six decisions, full-size estimate in 2 min 48 s (120 s per stage), live claim audit (5 claims, 4 researched) and guidance fetch (7 pages), AI-labelled reviews, snapshot, customer and internal packs of five files each, 12 downloads all HTTP 200 |
| Pilot-wave fix on `ui-recheck` | PASS | pilot sentence labelled "subset of vm_count"; conflict list holds 450, 80 and 500 (the ambiguous 80 stays a driver by design) and no 20; ambiguous row shows "confirm whether this is the estate size". Screenshot `pilot-intake.png` under `engagements/synthetic-demo/outputs/internal/audit/evidence/workbench-ui/` |
| Path traversal on downloads | PASS | `..%2F` returns 404 |

## Not done, skipped or unverified

- Word and PowerPoint themselves were not opened; files were opened with python-docx, openpyxl, python-pptx and rendered
  through LibreOffice. Excel formulas in the exports carry values written by the exporter, not an Excel recalculation.
- Sample packs are drafts: claim reviews are labelled as an AI assistant, one claim is unverified, two chosen options are
  unpriced, and no approval record is bound to a snapshot. They cannot reach "ready for issue".
- Rules extraction only (no model, no OCR). A real total written near pilot, wave or phase wording is shown as ambiguous.
- The paid-holiday policy exists at library level only; the pipeline has no such input. Consumption lines are not added to the
  sell price. Scenario runs were not part of the sample (no scenarios).
- Solver-based tests are time-limited (40 s) and can fail under CPU load; run nothing else heavy at the same time.
- Not built: in-app approval workflow, multi-user hosting, additional packs, live price ingestion.

## Dependencies and inventory

Added by APR-013: python-docx 1.2.0 and pypdf 7.2.0. No package was added by APR-014. The dependency inventory
`docs/validation/sbom.cdx.json` was regenerated on 2026-12-03 with pip-audit: 61 components (56 before; added lxml, pillow,
pypdf, python-docx, python-pptx; nothing removed or changed).
