# Contributing

This is a personal project in development. Read [`CLAUDE.md`](CLAUDE.md) first. It holds the rules this file only summarises.

## The rules that matter

- **Synthetic data only.** No customer, employer or personal data, anywhere: not in files, tests, examples, screenshots or commit messages. The repository is public.
- **No secrets, rate cards, inventories or RFPs.** `scripts/scan_secrets.py` checks for secrets. Review every new finding before adding it to `.secrets.baseline`.
- **Staffing hard constraints are not negotiable.** One row per position, 0 or 1, one continuous block, no fractional staffing. Never relax them to lower an estimate.
- **No approval is created or implied by an AI.** Approval records are written by a person by hand.

## Making a change

1. Branch from the latest `main`, one branch per change. Never work on `main`.
2. Keep the change small and say what it does and what it does not.
3. Run the gates: `pwsh scripts/validate.ps1` (lint, tests, workspace, secrets, dependency audit; about 10 to 13 minutes; run nothing else at the same time, because the solver tests fail under heavy CPU load). Report each gate as PASS, FAIL, BLOCKED or NOT RUN.
4. Open a pull request. A person approves the push and, separately, the merge. Merge with a merge commit: no squash, no rebase, no force push, no `--admin`.
5. If a change touches `site/`, it is published on merge (GitHub Pages deploys `site/` only). Check the live page afterwards.

## What CI covers, and what it does not

GitHub Actions (`.github/workflows/ci.yml`) runs on every pull request: the command lint, the permission guard, the
`.gitignore` guard, `ruff check`, `ruff format --check`, the secrets scan and the unit tests that do not need the solver.
It does not run the solver tests, the evals, the dependency audit or anything that needs a browser or LibreOffice. Those
need `pwsh scripts/validate.ps1` on your machine. A green CI run is not the release gate.

## Guards you may trip

- `scripts/lint_commands.py`: every file in `.claude/commands/` follows one template and may run only the project's entry points.
- `scripts/guard_permissions.py`: `.claude/settings.json` may not be widened. If a change is really needed, edit the allowlist in that script in the same diff, so a reviewer sees both.
- `scripts/guard_gitignore.py`: the personal-data rules in `.gitignore` must stay. Same rule for changes.

## Style

Plain, short sentences. Say what was checked and what was not. Do not overclaim: "guaranteed", "optimal" and "approved" need evidence and a person.
