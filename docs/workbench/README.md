# Azure Pre-Sales Workbench (release 0.3, slices 1 to 5)

A local, single-user web application on top of the existing estimator. It takes a pasted brief and uploaded documents,
turns them into reviewable requirements, helps design the solution from a versioned pack, and runs the existing
scheduler, validator and pricing. **Synthetic data only** (APR-001): the canonical model rejects anything else, and
there is no enforced security boundary between engagements (see `SECURITY.md`).

Approved scope: slices 1 and 2 (APR-013), then slices 3 to 5 (APR-014): Learn research and claim review, the bid pack
export, and acceptance evaluations. Not built: OCR, model extraction, an in-app approval workflow, multi-user hosting.

## Start it on Windows or in VS Code

Prerequisites are the same as the estimator (`README.md`): Python 3.13 in `.venv`, installed from `requirements.lock`.
This release adds two approved packages, `python-docx` and `pypdf` (slices 3 to 5 need nothing more); sync again once:

```powershell
uv pip sync requirements.lock --require-hashes --python .venv\Scripts\python.exe
.venv\Scripts\python.exe -m engines.workbench demo     # synthetic input bundle in fixtures\workbench, engagement lz-migration-demo
.venv\Scripts\python.exe -m engines.workbench serve    # http://127.0.0.1:8780/
```

In VS Code, open the repository folder, open a terminal (the `.venv` interpreter is picked up by `.venv\Scripts`), and run
the two commands above. `serve` binds to 127.0.0.1 only and prints the address. Stop it with Ctrl+C.

The existing commands are unchanged: `python -m engines.pipeline prepare, estimate, import, verify, rl, verify-rl, deck`.

## The workflow in the UI

| Stage | What you do | What you get |
|---|---|---|
| Intake | Paste a brief, upload files, or both. Mark each as "customer said" or "architect note" | Sources register, suggestions next to the original text with page, heading, sheet range or slide, conflicts, open material questions |
| Design | Apply accepted quantities as drivers, propose and accept decisions, include or exclude scope, name owners | Gaps list, unpriced scope, traceability from requirement to decision to work package |
| Estimate | Run with a time limit, add consumption and third-party lines | Staffing metrics, labour totals, solver status with run metadata, scenarios with method, cost-line inspector |
| Research | Audit the Azure claims found in uploaded documents, fetch the pack's guidance pages, ask a question | Claim records: verdict, applicability, evidence (title, URL, section, retrieval date, extract), proposed correction. A search result alone never gives Verified |
| Review | See open gaps, claim verdicts and the blockers for "ready for issue"; record who reviewed | Readiness per audience. Review is not approval |
| Export | Save a snapshot, choose audience and outputs | Word proposal, Excel estimate and resource plan, PowerPoint deck, SVG infographic, sales visual PowerPoint, ZIP and manifest |

Suggestions come from **rules**, not a model. Nothing reaches the canonical record until you accept it and press
"Commit accepted items", which writes a new immutable version through the existing storage layer.

## Try it with the synthetic bundle

`fixtures\workbench` holds: `chat-brief.txt` (paste it into the box), `contoso-rfp.docx`, `contoso-inventory.xlsx`,
`existing-proposal.pptx`, `annex-a-service-levels.pdf`, `scanned-site-survey.pdf` (reported as needing OCR) and
`previous-supplier-notes.txt` (contains instructions that are ignored). The chat says go-live 30 June 2027 and about
450 servers; the RFP says complete by 30 September 2027 and 500 virtual machines, so both conflicts appear.

## Estimate time

The solver needs time. The full demo size (500 VMs, 100 applications, 50 databases) was solved with 300 to 900 seconds per
stage in earlier runs; a short limit can end with "no solution found within the limits", which the UI reports as a failed
run that keeps earlier results. Scenarios run the solver again for each case and take several times longer.

## Lifecycle hooks

Application hooks are ordinary calls at workflow boundaries (`engines/workbench/hooks.py`); the CLI, the UI and the tests
all pass through them. `python -m engines.workbench hooks` and the Home screen list each hook and whether it is built.

| Hook | Status | Failure path |
|---|---|---|
| before upload | built | file rejected with a reason; other uploads continue |
| after extraction | built | file or fields marked failed; source record kept |
| before estimate | built | actionable errors; prior estimate untouched |
| after estimate | built | independent validator re-checks the stored schedule; run marked failed |
| on material edit | built | flags the estimate and review as stale; prior snapshot intact |
| before MCP call | built (slice 3) | only the Learn host, read-only search and fetch, sanitised public product query |
| after MCP response | built (slice 3) | source URL on learn.microsoft.com, citable title; instruction-like text removed |
| before export | built (slice 4) | snapshot hash, audience and output choice, draft eligibility |
| after export | built (slice 4) | file opens, snapshot id, date, status, price, weeks, deck checks, internal-field scan for customer files |

Repository-level: `scripts/hooks/workbench_guard.py` (a Claude Code hook in `.claude/settings.json`) checks schema drift
and internal content in the public demo. The same checks, in `engines/workbench/guards.py`, run in
`tests/unit/test_workbench_guards.py`, so `scripts/validate.ps1` enforces them without the hook.

## Known limits

- Rules extraction only; no model and no OCR. Microsoft Learn evidence needs network access to learn.microsoft.com; when it is
  unavailable the affected claims stay Unverified and earlier evidence is kept with its date.
- A pack is a draft until a person reviews the claims and an approval record names the exact snapshot and audience
  (`snapshot_sha256`, `audience`, `engagement` in an `APR-*.yaml` under `docs/approvals`). The app never creates one. An AI
  assistant's review is recorded as such and does not count.
- Customer outputs use an explicit allowlist and are scanned for internal figures, rates and internal wording, but the
  scan is a safety net, not proof that no confidential wording exists in free text a person typed into a decision.
- Evidence older than 30 days must be rechecked before issue.
- A priced consumption or third-party line is recorded and totalled per billing interval; it is not added to labour or the
  sell price, because no term, discount or margin has been set for it.
- Public holidays are unpaid in the engine; a paid-holiday policy is not an input (see the website cost trace).
- Single local user. Not multi-user hosting.

## Acceptance evaluations

`python scripts/run_workbench_evals.py` runs E01 to E12 (`tests/evals`) with recorded Learn responses and writes
`docs/validation/release-0.3-workbench-evals.md`. Add `--live` to also run the live Microsoft Learn check, which sends a
sanitised public query to learn.microsoft.com. A scripted run of the whole workflow is
`python -c "from engines.workbench import journey; journey.run('my-demo')"` (slow at full size; see `journey.py`).
