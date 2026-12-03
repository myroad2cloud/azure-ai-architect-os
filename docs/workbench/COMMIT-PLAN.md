# Commit plan for the uncommitted work (prepared 2026-12-03, nothing staged)

This is a proposal for the owner. No commit, push or publication has been made, and none is authorised yet. The last commit
is `cc5e453`. Check the plan with `git status --short` before use.

## Never commit
- `engagements/*` except `engagements/synthetic-demo` (git-ignored: local runs such as `bidpack-sample`, `ui-journey-final`,
  `ui-recheck`, `slice4-small`, `lz-migration-demo`).
- `Reference examples/` (customer-linked; already ignored). Only four named decks may ever be used, never committed.
- `Prompt/`: holds the owner's private source prompts (`CLAUDE.md` says the full brief is never committed) and one file names a
  client-linked deck. Keep out unless the owner decides otherwise.
- `.playwright-mcp/`, `renders/` folders, `*.pyc`, `.venv/`, local audit evidence under `engagements/synthetic-demo/outputs/`.
- Any secrets, rate cards, inventories or RFPs (the fixtures are made up; `scripts/scan_secrets.py` passes).

## Proposed commits (in this order)
Use the trailer `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>` on each. Do not force push.

1. **Estimator core after release 0.2** - `engines/commercial/summary.py`, `engines/excel/{importer,reconcile,workbook}.py`,
   `engines/pipeline.py`, `engines/scheduling/{solver,validator}.py`, `engines/validation/registry.py`,
   `tests/integration/test_estimate_roundtrip.py`, `tests/unit/{test_commercial,test_model,test_scheduling}.py`,
   `specifications/{02-system-architecture,08-excel-engine}.md`, `docs/validation/release-0.2.md`.
   Note: `engines/pipeline.py` also carries the workbench change (`input_files()`, scenario `run` and `method`); that part is
   small and may go here or with commit 4.
2. **Website audit and reference estimate test** - `site/index.html`, `site/styles.css`, `site/system-overview.svg`,
   `docs/assets/system-overview.svg`, `tests/unit/test_reference_estimate.py`, the website lines of `CHANGELOG.md`,
   the page-related lines of `README.md`.
3. **Deck engine, style profile, guards and RL workbook** - `engines/deck/`, `engines/rl/`, `registry/synthetic-rl-profile.yaml`,
   `scripts/hooks/deck_guard.py`, `scripts/render_deck.ps1`, `specifications/09-presentation-engine.md`,
   `tests/unit/test_deck_checks.py`, `docs/approvals/APR-011.yaml`, `APR-012.yaml`, the deck lines of `CLAUDE.md`,
   the deck hook entries of `.claude/settings.json`.
4. **Workbench slices 1 and 2 (intake, design, estimate)** - `engines/workbench/{__init__,__main__,workspace,extract,suggest,
   intake,pack,design,estimate,service,hooks,guards,fixtures,server}.py`, `engines/workbench/static/`, `packs/`, `fixtures/`,
   `scripts/hooks/workbench_guard.py` and its entry in `.claude/settings.json`, `scripts/scan_secrets.py`,
   `tests/unit/test_workbench_{intake,design_estimate,server,guards}.py`, `docs/workbench/{README,baseline-map}.md`,
   `docs/approvals/APR-013.yaml`, `requirements.in`, `requirements.lock`, `registry/approved-versions.yaml`,
   `docs/validation/sbom.cdx.json`, `pyproject.toml` (the E501 line belongs to commit 5).
5. **Workbench slices 3 to 5 (research, bid pack, evaluations)** - `engines/workbench/{research,fakes,bidpack_data,bidpack_build,
   export,journey}.py`, `tests/evals/`, `tests/unit/test_workbench_research.py`, `scripts/run_workbench_evals.py`,
   `docs/approvals/APR-014.yaml`, `docs/validation/release-0.3-workbench-evals.md`, `docs/validation/release-0.3.md`,
   `docs/workbench/{HANDOFF,COMMIT-PLAN}.md`, `pyproject.toml` (E501 ignore for `bidpack_*.py`).
   Limitation: `server.py`, `static/app.js`, `service.py`, `hooks.py`, `suggest.py`, `design.py` and `estimate.py` contain
   changes from both groups and cannot be separated by file; they go with commit 4 unless the owner wants `git add -p`.
6. **Docs, backlog and skills** - `docs/backlog.md`, `docs/limitations.md`, `CHANGELOG.md` (remaining lines), `README.md`,
   `.claude/skills/` (`consulting-slide-architect`, `azure-presales-resource-loading`), `.gitignore`.

## Mixed files that need hunk-level splitting (`git add -p`)
`CHANGELOG.md` (website, deck, workbench sections), `README.md`, `CLAUDE.md` (deck rule), `.claude/settings.json` (deck hooks and
the workbench hook), `pyproject.toml`, `engines/pipeline.py`, `docs/backlog.md`, `docs/limitations.md`.

## Commands (run by the owner, or after the owner approves)
```powershell
git status --short
git add <files of one group>            # use: git add -p <mixed file>
git diff --cached --stat                # check the group, then:
git commit                              # message ends with the Co-Authored-By trailer
pwsh scripts/validate.ps1               # run after the last commit; all five gates must be PASS
```
Pushing, tagging, a release and GitHub Pages changes are separate decisions (remote Git, publication and release need explicit
approval).

## Owner decisions that still gate a commit or release
Licence choice, GitHub repository description, whether to publish a sample workbook, whether `Prompt/` stays out, design
acceptance of the infographic and sales visuals, a paid-holiday option in the engine.
