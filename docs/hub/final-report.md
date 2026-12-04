# Pre-Sales Tools Hub: final report (local build, 2026-12-04)

Synthetic data only. Everything here is built locally on branch `presales-tools-hub`. Nothing is committed, pushed, deployed or published. No person has reviewed or approved any of it.

## 1. What was built

| Part | Files | State |
|---|---|---|
| Tools directory | `site/tools/index.html` | Built |
| RFP-to-Estimate Explorer | `explorer.html`, `explorer.js` | Built. REQ-007 is fully traced. REQ-011 (backups) shows its missing links. |
| Resource Loading Checker | `checker.html`, `checker.js`, `staffing-core.js` | Built. Editable grid, one-position phone view, text editing, reset, recovery states. |
| Azure Claim Review Demo | `claims.html`, `claims.js` | Built. Five claims. CLM-005 stays Unverified. |
| Sample bid pack | `pack.html`, `pack.js`, `pack/` | Built. Five draft files, one ZIP and a manifest. |
| Home page | `site/index.html` | Two lines added: a Tools nav link and a "Try the tools" button. |
| Public data | `data/case.json`, `claims.json`, `staffing-cases.json`, two CSVs | Generated from snapshot SNAP-002 by `engines/workbench/hubdata.py`. |
| Release check and bundle scan | `engines/workbench/hubpack.py` | Built. |
| Docs | `docs/hub/baseline-map.md`, `wireframes.md`, this report | Written. |

The "guided bid journey" from the master prompt is the home page, then the Tools directory, then the three tools. It is not a separate wizard.

## 2. Decisions made by the AI that the owner should check

1. **Trace links are curated.** The source data records no link from a requirement to a decision, a gate or a work package. `fixtures/hub/trace-map.yaml` supplies them. The pages say so. They are demo links, not recorded data, and no person has reviewed them.
2. **One snapshot backs everything.** SNAP-002 was recreated after a scenario label bug (fixed in `estimate.py`). Requirement IDs shift between regenerations, so the trace map is pinned to the SNAP-002 SHA-256.
3. **Money published.** Scenario total costs and the headline price are public, as the Evidence page already shows them. Day rates, margins, idle cost, paid hours and per-position or per-work-package money are not. Owner decision pending.
4. **Existing drafts were not shipped as they were.** The release check refused the earlier PowerPoint files because the python-pptx template named a real person as "last modified by". Both builders now set a synthetic label. The pack comes from a fresh export (EXP-005) of the same snapshot. The older exports are untouched.
5. **Secrets baseline.** 10 entries were added to `.secrets.baseline`: 3 for the SNAP-002 hash and 7 for SHA-256 values in `pack.json`. Each was checked to be a public content fingerprint. This is the AI's judgment, not a person's review.
6. **Relaxed page policy for tool pages only.** Tool pages allow same-origin scripts and same-origin requests. The existing pages keep the no-script policy.

## 3. Gate results

Full run (`pwsh scripts/validate.ps1`), repeated on the final state of the work, including the E10 and E01 tests, the "Back to list" fix and the `CLAUDE.md` update:

| Gate | Result |
|---|---|
| lint | PASS |
| tests | PASS (421 passed, 1 skipped: the live Learn check, not requested) |
| workspace | PASS |
| secrets | PASS (0 unreviewed, 72 reviewed) |
| dependency-audit | PASS (no known vulnerabilities) |

The earlier run after checkpoint 4 had 409 passed. This run adds the boundary tests and passes all five gates. After it, only these two documents (this report and `CLAUDE.md`) were edited, to record the result; no code or site file changed.

## 4. Evals

| ID | Check | Result | Evidence and limits |
|---|---|---|---|
| E01 | Navigation and direct links | PASS | Site copy served under `/azure-ai-architect-os/`. All 7 pages reached from the home page, no failed request, no console error, data loaded, all 6 pack downloads return 200. A test pins that no link starts at the domain root. **Not tested:** the real deployed site. |
| E02 | Staffing validation | PASS | 13 shared cases and 8 text cases, run in the browser rules and in the Python validator. A valid example is accepted. A split block, fraction, negative value and duplicate ID are rejected and name the position and week. |
| E03 | Peak staffing | PASS | Hand-calculated weekly counts, peaks and totals, including tied peak weeks (W3 and W5). |
| E04 | Browser and engine parity | PASS | A Node test runs the same cases through `staffing-core.js` and compares with the engine. |
| E05 | Requirement trace | PASS with a limit | The Explorer follows a requirement through all seven steps and shows gaps. Checked by hand and by fixture tests. There is no end-to-end browser test of every requirement. Links are curated (see section 2). |
| E06 | Scenario integrity | PASS | The fixture validator checks method, solver status, figures and run settings against the saved snapshot. "Proven infeasible" needs a recorded proof. |
| E07 | Claim integrity | PASS | Verified claims need fetched learn.microsoft.com evidence. Conditional claims keep their conditions. An unverified claim carries no proposed wording. |
| E08 | Downloads | PASS with a limit | All files open with their libraries, hashes and sizes match the manifest, ZIP entries equal the downloads. **Not done:** a visual inspection of the files. Word and PowerPoint were never opened in Office. |
| E09 | Cross-output reconciliation | PARTIAL | The pack check pins the snapshot hash and id to the public case data and requires the snapshot id, DRAFT status, price and weeks in each file. It does not compare every scope item, date and figure across every output. |
| E10 | Public data boundary | PASS with a limit | The whole built site is scanned, including inside nested archives and Office XML. A seeded marker is found in all 7 hiding places tested. The built site is clean, including against the real snapshot's figures and day rates. **Not covered:** text inside image pixels. |
| E11 | Browser resilience | PASS | Checker: reset, missing fixture, both fixtures missing, unsupported version, and no data sent (static tests plus a request log of same-origin GETs). Claims and Pack: recovery panels and reload tested. Explorer: static safety tests and recovery code, not browser-tested for a missing file. |
| E12 | Accessibility and layout | PASS with limits | Chromium only. No sideways scroll from 320 to 1920 px. Lowest contrast 5.92:1. One h1 and one main per page, no heading skips, no unlabelled controls, no duplicate IDs. Every Tab stop has a visible focus ring and nothing is hidden or covered. Controls work by keyboard. A 27 px "Back to list" link was found and fixed. Chart text alternatives are in place on the Checker. **Not done:** a screen reader, other browsers. Keyboard visibility was confirmed with instant scrolling; smooth scrolling in the headless browser gave false misses that I judge to be a timing effect. |
| E13 | Regression | PASS with a limit | All gates PASS (section 3). Existing pages keep their policy and the pinned file list passes. The documented estimator and workbench entry points were exercised by the existing test suite, not run separately by hand. |

## 5. User experience checks

UX01 to UX06 need a first-time human reviewer. **None was run. None is reported as passed.** What exists to support them:

| ID | What is in place | What a reviewer must still show |
|---|---|---|
| UX01 Choose a starting point | Home page "Try the tools" button, Tools directory with three cards and the pack link | A first-time reviewer reaches the right tool without coaching |
| UX02 Follow a requirement into cost | Explorer shows gate, owner, work package, hours and the artifact for REQ-007 | The reviewer finds the Wave 1 gate, owner, estimate line and artifact from the home page |
| UX03 Find and fix a staffing gap | Checker names the position and week, and the gap can be fixed by keyboard at 390 px | A person does it, with a record of the first action and wrong turns |
| UX04 Interpret status | Checker explains "valid grid" versus "feasible schedule". Claims explains sample versus live. Pack says draft, not approved. | The reviewer explains all three in their own words |
| UX05 Recognize sandbox boundaries | A sandbox chip and the note "Your edits stay in this page" | The reviewer says what changed and which snapshot still backs the pack |
| UX06 Recover from missing data | Recovery panels with Reload and a way back on Checker, Claims, Explorer and Pack | A person meets one and recovers |

## 6. Known limits and open items

- Chromium only. No screen reader. Not tested on the deployed site.
- The pack files were not looked at visually and were never opened in Word, PowerPoint or Excel. They were checked structurally and with open-source libraries.
- The pack still has nine reasons it is not ready to issue (two open design decisions, four AI-reviewed claims, one unverified claim, AI-reviewed guidance references, no approval). They are listed on the pack page.
- Curated trace links are not source data.
- Regenerating the pack changes file hashes and needs new `.secrets.baseline` entries.
- The Explorer's "Artifact" step says which outputs exist, but not which output mentions which requirement. That link is not recorded.
- The Evidence page and the Tools Hub both publish scenario total costs and the headline price (owner decision).
- Work left from the master prompt: UX01 to UX06 with a reviewer, a full E09 cross-output comparison, a visual check of the pack files, and a screen-reader pass.

## 7. What the owner has to decide or approve

1. Whether to commit this work (including the `estimate.py`, deck-builder and `.secrets.baseline` changes).
2. A separate approval to push and open a draft pull request, and a separate approval to merge. The Pages workflow deploys `site/` only, so the data and the pack go live on merge.
3. Whether scenario total costs and the headline price stay public.
4. Whether the sample pack (Word, Excel, PowerPoint) may be published. This was already an open owner decision.
5. Whether to repeat the full gate run first. It takes about 12 minutes.
