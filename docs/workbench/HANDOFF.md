# Handoff: workbench release 0.3, slices 3 to 5 (written 2026-12-03)

## APR-015 slice: done and self-tested (2026-12-03)
Built: `engines/workbench/review.py` (checklist, unsigned request, safe file read), attestation for human claim and guidance
reviews, stricter `Exporter.approval_for`, routes `/review/checklist`, `/review/request`, `/review/file/<name>`, Review screen
(snapshot and audience pickers, "Generate reviewer checklist", "Create approval request", created file shown, list of claims
that still need a person) and Research screen (attestation checkbox "I am a person and I made this decision" gating
"Record review" for a person; a confirm step for guidance review). Request and checklist files go to
`engagements/<id>/outputs/reviews/`, not `docs/approvals/`.
Checked: E13 PASS (alone and in the full eval run, 18 passed 1 skipped without `--live`); two new server tests; browser run
on a fresh engagement `ui-apr015` (checklist and both requests created, request shows `decision: pending`, checkbox gating,
claims list; no human review was submitted); five gates PASS (292 collected, 1 skipped).
Fixed on the way: E13 expected an internal-audience approval to be `None` for internal (it is a valid internal record); E09
compared the price without the zero-stripped Excel form (same defect class as the earlier `check_artifact` fix).
Limits: a client calling the API can still send `attested: true`; the control is the UI plus the audit log, not identity
proof. The live Learn check was last run with `--live` earlier on 2026-12-03; the latest report says NOT RUN for it. Word and
PowerPoint were not opened. No approval record exists; sample claim reviews are `ai-assistant` and still block "ready for issue".


Read this first in the next session. Nothing is staged, committed or pushed. Remote Git, publication, deployment, licence and
external sharing stay out of scope until the owner says otherwise.

## Authority
- APR-013: slices 1 and 2. APR-014 (`docs/approvals/APR-014.yaml`): slices 3, 4 and 5, synthetic data, read-only Microsoft
  Learn queries with sanitised public product terms. No approval of any estimate, claim verdict or customer issue exists.

## What is built (all local, uncommitted)
- Slice 3 research: `engines/workbench/research.py` (Learn MCP adapter, query sanitiser, claim review, guidance evidence,
  hooks before and after MCP call), `fakes.py` (recorded Learn server for tests), routes in `server.py`.
- Slice 4 export: `bidpack_data.py` (snapshot, customer allowlist, restricted values), `bidpack_build.py` (Word, Excel,
  PowerPoint, SVG infographic, sales visual PowerPoint), `export.py` (snapshots, readiness, export, leak scan, manifest, ZIP,
  hooks before and after export), UI screens Research, Review, Export in `static/app.js`.
- Slice 5 acceptance: `tests/evals/` (E01 to E12 plus live check), `scripts/run_workbench_evals.py`,
  `engines/workbench/journey.py` (scripted full run), report `docs/validation/release-0.3-workbench-evals.md`.
- Other edits: `suggest.py` (whole-word products, "requires" is an obligation), `design.py` (guidance status), `estimate.py`
  (claim verdict no longer flags the estimate), `engines/deck/theme.py` (footer parameter), `pyproject.toml` (E501 ignore for
  `bidpack_*.py`), `engines/rl/workbook.py` line wrap, docs (README, CHANGELOG, backlog), two skills under `.claude/skills/`
  (`consulting-slide-architect`, `azure-presales-resource-loading`).

## Results so far
- Evals: E01 to E12 all PASS (18 tests) including the live Learn check on 2026-12-03 (outputs of `run_workbench_evals.py --live`).
- Real UI (Playwright, engagement `bidpack-sample`): Research, Review and Export screens render; creating a bid pack and
  downloading the ZIP works (zip content type, attachment header, path traversal refused with 404).
- Full-size sample pack (500 VMs, 100 apps, 50 DBs, 120 s per stage, no scenarios): both audiences complete, five files each.
  Location: `engagements/bidpack-sample/outputs/bidpack/{internal,customer}/snap-001-exp-00N/` (git-ignored). Status is
  "DRAFT: not approved for issue".
- Gates in `pwsh scripts/validate.ps1`: all five PASS (lint, tests 287 passed and 1 skipped live check, workspace, secrets, dependency-audit), final run 2026-12-03.

## Closed: the tests gate (fixed)
Two stale tests expected Research, Review and Export to be "not built" (updated). A real bug withheld the Excel workbook when
the price ended in a zero (Excel stores 3237111.4, the check looked for 3237111.40); fixed in `export.check_artifact` with a
regression test in `tests/unit/test_workbench_guards.py`. Solver-based tests use a 40 s limit because 15 s failed under load.

## Known gaps to report honestly
- (Closed 2026-12-03) The whole journey was run in the real browser on a fresh engagement `ui-journey-final`: new engagement,
  chat plus six uploads, review and commit (v2), conflicts and questions, design, full-size estimate (500/100/50, 120 s, done in
  2 min 48 s), live Learn claim audit and guidance fetch, AI-labelled reviews, snapshot, customer and internal packs (5 files
  each, none withheld), 12 downloads all HTTP 200. Playwright drove real buttons; two `prompt()` dialogs were stubbed.
- (Fixed 2026-12-03) The pilot-wave quantity no longer conflicts with the estate size: `suggest.quantity_scope` classifies each
  quantity as total, subset or ambiguous; subsets keep their source but have no driver. 16 new tests in
  `tests/unit/test_workbench_intake.py`. Remaining risk: a total written near wave or phase wording is shown as ambiguous, never guessed.
- Reviewer entries in the sample are recorded as `ai-assistant`, so every claim blocks "ready for issue". A person must review.
- Sample issue blockers: Resilience and Security baseline decisions open, claim CLM-005 customer-specific Unverified, AI-only
  claim reviews, no approval record bound to the snapshot.
- E05 verdict correctness is the reviewer's decision; the app only proposes. Paid-holiday case (E08) is library-level only; the
  pipeline has no paid-holiday input.
- Not built: OCR, model extraction, in-app approval workflow, multi-user hosting.
- Docs refreshed 2026-12-03: `specifications/09-presentation-engine.md`, `docs/limitations.md`, `docs/validation/release-0.2.md`.
  Release 0.3 report written (`docs/validation/release-0.3.md`), SBOM regenerated (`docs/validation/sbom.cdx.json`, 61 components),
  commit proposal written (`docs/workbench/COMMIT-PLAN.md`). Final gates 2026-12-03: all five PASS, 287 passed and 1 skipped; evals E01-E12 and live check PASS.
- The sample customer deck cover and phase ordering were inspected by render; PowerPoint and Word themselves were not opened.

## Owner decisions still open
Commit and split of mixed files (CHANGELOG is mixed), licence, GitHub description, whether to publish a sample workbook,
paid-holiday option in the engine, slice 4 design acceptance (infographic and visuals), the missing `/strawman` definition
for the `consulting-slide-architect` skill.

## Launch
```powershell
.venv\Scripts\python.exe -m engines.workbench serve        # http://127.0.0.1:8780/ (add ?e=bidpack-sample)
python scripts\run_workbench_evals.py [--live]              # E01 to E12 report
pwsh scripts\validate.ps1                                   # five gates
```
