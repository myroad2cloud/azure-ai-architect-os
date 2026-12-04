# Pre-Sales Tools Hub: baseline map

Date: 2026-12-04. Branch `presales-tools-hub`, from `main` at `5884573`. Read-only inspection plus this note. Synthetic data only. Nothing here is an approval.

## Where things stand

| Place | State |
|---|---|
| Live deployment | https://myroad2cloud.github.io/azure-ai-architect-os/ serves `site/` from `main` (`5884573`, deployed 2026-12-04). Two pages: `index.html`, `evidence.html`. |
| Repository default branch | `main` at `5884573`. Merged: PRs 1 to 6. |
| Local working tree | Branch `presales-tools-hub`. Untracked: `Prompt/` (owner's private prompts). `CLAUDE.md` has uncommitted edits (status text only). Nothing is committed for the hub. |

## Pages and policy (confirmed)

- Pages workflow: `.github/workflows/pages.yml` uploads the `site/` folder only, on pushes to `main` that touch `site/**` or the workflow. The project path is `/azure-ai-architect-os/`.
- Page policy today: `default-src 'none'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'`. No scripts, no inline styles, nothing external.
- `tests/unit/test_publishing.py` pins the exact file list and fails on `<script`, inline styles and external links for the two current pages. The hub needs same-origin scripts on tool pages only. The test must change to allow `<script src="...">` from the same folder on the tool pages and keep every other rule for the existing pages. The authorisation for this is in the owner's hub prompt.

## Capability map

| Capability | Evidence (file or observation) | Reuse decision | Gap |
|---|---|---|---|
| Public site shell, styles, nav | `site/index.html`, `site/styles.css` | Reuse styles and components. Add Tools to the main nav and rework the two homepage buttons. | No tools directory or tool pages. |
| Saved snapshot with traceable records | `engagements/ui-journey-final/workspace/exports/SNAP-001.json`: 12 requirements, 6 gates, 17 work packages, 56 positions, 9 scope areas, 6 decisions, 5 claims, `open_gaps` 0, solver status `feasible-not-proven-optimal`, canonical v3, snapshot sha256 `2c026010...` | Use as the public case source. Export through the existing customer-view allowlist. | The folder is not tracked in Git. A committed, reproducible public fixture must be generated. |
| Requirement to gate link | Gates link to work packages (`pack.yaml`: G2 to WBS-004, G3 to WBS-005 and WBS-013, G4 to WBS-006, G5 to WBS-015, G6 to WBS-009, WBS-016, WBS-017). Work packages link to positions (`positions[].work_packages`) and to each other (`depends_on`). | Reuse these links as they are. | **No recorded requirement-to-gate or requirement-to-work-package link.** The Explorer needs an explicit, reviewed trace map (demo choice) and must label it so. |
| Wave 1 example requirement | The prompt's sentence "The landing zone must be accepted before Wave 1 starts" is **not** in the snapshot. Closest recorded wording: REQ-006 (hub-and-spoke landing zone with ExpressRoute) and REQ-007 (pilot wave of 20 VMs). | Use recorded wording only: trace REQ-007 through G4 and G3. Show G3 "Landing zone readiness" as the gate before the pilot. | Do not invent the sentence. If the owner wants it, add it as a synthetic source line and regenerate. |
| Fully traced and missing-link examples | Full chain possible for REQ-007: pilot wave, G4 Pilot wave exit (delivery director), WBS-006, MIGR positions, estimate lines. Hypercare (REQ-012) traces to WBS-009 "Hypercare and operational handover" and G6. REQ-011 (backups kept 30 days) matches no work package (checked all 17 descriptions and deliverables) and no gate. | Use REQ-007 as the traced case and REQ-011 as the missing-link case. Show REQ-011 as "no work package, gate or estimate line recorded". | The link from a requirement to a gate or work package is a curated demo map, not recorded data. It must be reviewed and labelled. |
| Requirement status | All 12 requirements have status `clarification-required`. None are resolved. | Show the status honestly. | The "review status" the prompt asks for is "clarification required", not "accepted". |
| Estimate and staffing figures | Metrics in the snapshot: 56 positions, 28 peak concurrent, 14,755 assigned hours, last week 34. `weekly_headcount` per week. The Evidence page uses a different run (`synthetic-demo`: 51 positions, 39 weeks). | Hub uses one snapshot throughout. Label the Evidence page as a separate run, as the screens note already does. | Two synthetic runs exist. Hub pages must say which one a figure comes from. |
| Scenarios and solver evidence | Snapshot `estimate.scenarios[]` carries `changed_input`, `method`, `status`, `gap`, `run` (solver, seed, time per stage, stages) and `total_cost`. **This snapshot holds only the reference scenario** (reoptimized, `feasible-not-proven-optimal`). The five-scenario set (repriced rate rise, 70% productivity, landing zone four weeks later with "proven infeasible under the weekly migration limits", scope up 10%) is in the `synthetic-demo` run behind the Evidence page. | Show changed input, method, status and recorded run settings from whichever run holds them. Say "Proven infeasible" only where the record has that status. | Scenario evidence and the guided case would come from two different runs unless the case snapshot is regenerated with scenarios (several minutes of solver time, different figures). Decision needed. |
| Staffing rules | `engines/staffing/rules.py` (codes `INTERMITTENT`, `NOT_BINARY`, `NOT_INTEGER`, `DUPLICATE_ID`, `BAD_ID`, `MISSING_VALUE`), `tests/unit/test_staffing.py`. | Reuse as the oracle for the browser checker's fixtures. | Browser JavaScript needs a small rule set (identity, 0 or 1, one block, duplicates, peak). A shared fixture file must prove parity. |
| Resource loading workbook | `engines/rl`, plus the bid-pack Excel builder. | Reuse for the sample XLSX. | Not yet rebuilt from the public fixture. |
| Claim review | `engines/workbench/research.py` (read-only Microsoft Learn MCP adapter, sanitiser, `ClaimReview`). Snapshot claims: CLM-001 Contradicted, CLM-002 Verified with conditions, CLM-003 Contradicted, CLM-004 Verified with conditions, CLM-005 Unverified. | Publish all five. Conditional and unverified examples already exist. | Claim `reviewer_kind` is `ai-assistant`: shown as a draft, never as a person's review. The last full eval run reported the live Learn check as NOT RUN, so any "fetched" evidence is dated 2026-12-03 and not rechecked in this run. |
| Customer-safe view | `engines/workbench/bidpack_data.customer_view(snap)`, `export.leaks(...)`, `guards.public_leaks(...)`. | Reuse. Build the public fixture from `customer_view`, never from the raw snapshot. | The raw snapshot holds `rates` (18 day rates) and per-position `cost`. These stay out of the public fixture. |
| Bid-pack generators | `engines/workbench/bidpack_build.py`: `build_docx`, `build_xlsx`, `build_deck`, `build_visuals`, `build_infographic`, plus ZIP and manifest in `export.py`. | Reuse all. | Word and PowerPoint were never opened in Office; only structural checks and LibreOffice renders. This must be stated on the page and in the report. |
| Validation gates | `pwsh scripts/validate.ps1` (lint, tests, workspace, secrets, dependency-audit), evals E01 to E13 in `tests/evals`. | Reuse. Add hub checks to the normal test run. | Hub evaluation IDs (E01 to E13, UX01 to UX06) are the prompt's, separate from the workbench evals. They need their own test module and report. |

## Pre-existing issues (not regressions)

1. `engagements/` folders are untracked, except four `synthetic-demo` files. Anything built from them must be committed as a fixture to be reproducible.
2. The workbench Export screen fails for engagements saved before `reviewer_kind` existed, including `ui-journey-final`. The snapshot file itself carries `reviewer_kind`, so building from the snapshot may work; to be confirmed when the pack is built.
3. The Evidence figures (51 positions, 39 weeks) and the snapshot figures (56 positions, 34 weeks) come from different runs.
4. `scripts/build_staffing_chart.py` reads an untracked estimate file, so its test skips on a clean clone.
5. The live Learn check has not been rerun since 2026-12-03.
6. The Responsive article (https://www.responsive.io/blog/presales-tools) has not been re-read in this run. The five-category map comes from the table in the owner's prompt. Status: Unverified.

## Decisions taken at baseline

- Case source: `hub-case SNAP-002 (regenerated), exported through `customer_view`. Reason: the richest recorded links and zero open gaps.
- The public fixture is generated by a script, validated, and committed only after the owner approves a commit.
- Browser JavaScript is limited to the staffing checker's rules and page state. Costing, scheduling and verdicts stay in Python and arrive as fixture data.
- Fixture IDs in URLs are stable public IDs (`REQ-007`, `G4`, `WBS-006`, `CLM-005`). User text never goes into a URL.

## Open questions for the owner

1. Wave 1 wording: use the recorded REQ-006 and REQ-007, or add the prompt's sentence to the synthetic RFP and regenerate the snapshot?
2. Publishing a sample workbook is still an open owner decision (see `CLAUDE.md`). The hub builds the pack locally only. A public release needs the owner's approval.
3. Scenarios: show the five scenarios from the `synthetic-demo` run on a clearly labelled separate panel, or regenerate the case snapshot with scenarios so one snapshot backs everything? Recommendation: regenerate once the fixture generator exists, so figures reconcile (E09).

## Update: case snapshot regenerated (2026-12-04, after the owner's decisions)

The owner chose to use the recorded requirement wording and to regenerate the case snapshot. A new engagement `hub-case` was built with the scripted journey (`engines.workbench.journey.run`, 60 s deterministic time per stage, scenarios on, live read-only Microsoft Learn lookups with public product terms only). It took 348 s. A bug was found and fixed on the way: the workbench cut a scenario label at the first full stop, so "productivity factor 0.70" showed as "productivity factor 0" (`engines/workbench/estimate.py`, test `tests/unit/test_scenario_label.py`). The snapshot was then recreated from the saved estimate without a new solver run.

| Item | Value |
|---|---|
| Engagement and snapshot | `hub-case`, `SNAP-002`, canonical v3, snapshot sha256 `0d4e8c87...`, estimate stem `estimate-v0003-e02a1308` |
| Records | 12 requirements (all "clarification-required"), 6 gates, 17 work packages, 63 positions, 4 accepted decisions, 5 claims |
| Estimate | 63 positions, peak 26, 14,755 assigned hours, last week 39, solver status `feasible-not-proven-optimal` |
| Open gaps | 2, both real and kept: no decision on Resilience (DEC-P5) and on Security baseline (DEC-P6). The scripted run accepted only four decisions. |
| Scenarios | baseline (reoptimized), cost rates +5% (same plan repriced), productivity factor 0.70 (reoptimized), landing zone four weeks late (capacity pre-check, no solver run, status `infeasible`), quantities +10% (reoptimized). All carry run settings. |
| Claims | CLM-001 Contradicted, CLM-002 Verified with conditions, CLM-003 Contradicted, CLM-004 Verified with conditions, CLM-005 Unverified (no evidence). Evidence for 001 to 004 was fetched live on 2026-12-04 (`fetched: true`). All reviewer entries are `ai-assistant`. |
| Exports | Internal and customer drafts, all five artifact types, status "DRAFT: not approved for issue", no partial files. |

Two consequences:
- **Requirement IDs are not stable across regenerations.** The earlier snapshot numbered backups REQ-010; this one numbers it REQ-011. The hub fixture must be pinned to `SNAP-002` and its hash, and the trace map must be checked against it by a test.
- **The case figures differ from the Evidence page** (63 positions and 39 weeks here, against 51 positions and 39 weeks there). The pages must say which run a figure comes from. The numbers on the Evidence page are not changed.

Open owner questions 1 and 3 above are closed by this decision. Question 2 (publishing a sample workbook) stays open.

## Checkpoint 2: fixture generator (2026-12-04)

| Piece | File |
|---|---|
| Generator and validator | `engines/workbench/hubdata.py` (`python -m engines.workbench.hubdata build --engagement hub-case --snapshot SNAP-002`, then `check`) |
| Curated links (pinned to `SNAP-002` and its hash) | `fixtures/hub/trace-map.yaml` |
| Public fixture | `site/tools/data/case.json`, `site/tools/data/claims.json` |
| Tests | `tests/unit/test_hub_fixture.py` (22 tests), `tests/unit/test_scenario_label.py` (5), `tests/unit/test_publishing.py` (now lists the `tools` folder) |

What the generator refuses: a link that does not resolve; a "traced" requirement whose gate follows none of its work packages; a duplicate ID, fraction, negative value or interrupted block (it runs the engine's own staffing validator); a headcount or hours total that does not reconcile; "Proven infeasible" without a recorded proof; a Verified claim without fetched Microsoft Learn evidence; a conditional claim that lost its conditions; an unverified claim with proposed wording; evidence from outside learn.microsoft.com; any field outside the allowlist; and internal figures, day rates or internal wording (figures are compared by value, so `1670042.0` matches `1,670,042.00`).

Published on purpose: scenario total costs (the Evidence page already shows them, labelled made up) and the headline price. Not published: day rates, margins, idle cost, per-position and per-work-package money, paid hours. Per work package the fixture gives effort hours and share of effort instead.

## Checkpoint 3: Resource Loading Checker (2026-12-04)

| Piece | File |
|---|---|
| Page | `site/tools/checker.html` (own page policy: `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'`; no inline script, no inline style) |
| Browser rules | `site/tools/staffing-core.js` (runs in the browser and under Node; no DOM, no network) |
| Page script | `site/tools/checker.js` (two same-origin GETs: `data/case.json`, `data/staffing-cases.json`; edits live in memory; text is set with `textContent` only) |
| Styles | `site/tools/tools.css` (tool pages only) |
| Shared test cases | `fixtures/hub/staffing-cases.json`, copied byte for byte to `site/tools/data/` by the generator, with two sample CSVs (`practice-example.csv`, `published-staffing.csv`) |
| Capacity per week | `week_info` in `case.json`, from the engine's own calendar code: weeks 3, 7, 13, 22 and 36 are reduced-capacity (public holiday) |
| Tests | `tests/unit/test_hub_staffing.py` (52 tests; the browser rules run under Node and are compared with the engine and with hand-calculated results), `tests/unit/hub_js/run_staffing_cases.js` |

Deviation from the prompt's example: the practice IDs are `A-01` and `T-01`, not `A01` and `T01`. The engine's ID rule (letters, hyphen, two or three digits, such as `MIG-ENG-01`) rejects `A01`, and the browser rules must not be more permissive than the engine. The message reads "Azure Architect A-01 has an assignment gap in W3. A position must have one continuous staffing block."

What the page checks: a unique and well-formed ID, a value in every week, whole numbers 0 or 1 only, one continuous block, and no role split across positions. It states that a valid grid is not a feasible schedule: the Python solver decides that, using capacity, dependencies and change windows. Holiday weeks are shown apart from staffing (hatched, marked H), and published figures are labelled apart from sandbox edits.
