# Azure AI Architect OS

Release 0.1 foundation, the 0.2 estimation core and the 0.3 Azure Pre-Sales Workbench. Built and self-tested by the builder; 0.2 and 0.3 await owner review. **Not production ready. Synthetic data only.**

![The problem this solves and how to use it](docs/assets/system-overview.svg)

Website: https://myroad2cloud.github.io/azure-ai-architect-os/

## What works

- Typed canonical records and exported JSON Schemas (`config/schemas/`).
- Versioned, atomic, engagement-scoped storage with hash checks.
- Validated registries for repositories, sources, dependency versions and routing.
- A synthetic engagement at `engagements/synthetic-demo/`.
- A staffing validator for the hard constraints (`engines/staffing/`).
- Weekly whole-person scheduling with an independent validator, costs, margins and scenarios.
- An internal Excel workbook with live formulas, reconciliation and controlled import.
- A solution deck for the demo: `python -m engines.pipeline deck synthetic-demo`.
- A resource loading (RL) workbook in the supplied template layout: `python -m engines.pipeline rl synthetic-demo`.
- A local workbench: `python -m engines.workbench serve` (chat and file intake, design, estimate, read-only Microsoft Learn claim review, draft bid pack, reviewer checklist and unsigned approval request). Review is not approval: approvals are records a person writes by hand.

## Run the demo

```powershell
.venv\Scripts\python.exe -m engines.pipeline estimate synthetic-demo
```

Takes several minutes. Recalculation and import: [specification 08](specifications/08-excel-engine.md).

## Work with slash commands

Open the folder in Claude Code and run the commands in order. Each is a short wrapper around a Python entry point; the code
calculates, the assistant reports, and a person decides. Details: [SETUP.md](SETUP.md).

New here? Run `/start` first. It runs made-up files through intake, estimate and export in a throwaway engagement and
shows you the result, so you see the whole flow before you use your own files.

```
 /setup        /intake          /estimate        /export          /review          /outcome
   |              |                |                |                |                |
   v              v                v                v                v                v
 folders and   read inputs/;    run the solver   snapshot and     blockers, claim   record the
 engagement    suggest          and pricing;     draft pack with  verdicts and an   result against
               requirements     report status    release checks   AI second view    the snapshot
               (you accept)     honestly                          (advice only)     (a memory aid)
```

Put your **synthetic** files in `inputs/` (Git ignores them). `/reset` clears them after you type a confirmation. The same
steps run without Claude Code: `python -m engines.workbench setup|intake|estimate|review|export|outcome|reset`.

CI checks every pull request (the command lint, the permission and `.gitignore` guards, lint, format, the secrets scan and
the unit tests that do not need the solver). It is not the release gate: `pwsh scripts/validate.ps1` still is.

## What does not exist yet

Only eight workflow commands exist (the others in `config/workflows/routing.yaml` are proposed), no model extraction or OCR (extraction uses fixed rules), no in-app approval workflow, no multi-user or hosted use, no live price ingestion. Bid-pack files are drafts and were not opened in Word, Excel or PowerPoint. See [docs/backlog.md](docs/backlog.md) and [docs/limitations.md](docs/limitations.md).

## Set up (Windows, PowerShell 7)

Needs Python 3.13 and [uv](https://docs.astral.sh/uv/). These commands download packages from PyPI.

```powershell
uv venv .venv --python 3.13
uv pip sync requirements.lock --require-hashes --python .venv\Scripts\python.exe
```

## Validate

```powershell
pwsh scripts/validate.ps1            # lint, tests, workspace, secret scan, dependency audit
pwsh scripts/validate.ps1 -Offline   # skips the dependency audit, which needs the network
```

After changing a model: `.venv\Scripts\python.exe -m engines.validation --export-schemas`.

## Layout

| Path | Content |
|---|---|
| `engines/` ([README](engines/README.md)) | Deterministic code: model, storage, staffing, scheduling, estimation, commercial, Excel, deck, validation, workbench |
| `config/` ([README](config/README.md)) | Data the code reads |
| `config/schemas/` | Generated JSON Schemas |
| `config/registry/` | Sources, approved versions, role bands, assumptions, synthetic WBS and RL profile |
| `config/workflows/` | Routing definition |
| `config/packs/` | Versioned solution packs |
| `fixtures/` ([README](fixtures/README.md)) | Synthetic inputs for tests and demos |
| `tests/` ([README](tests/README.md)) | Unit, integration and eval tests |
| `scripts/` ([README](scripts/README.md)) | Gates, guards and hooks |
| `specifications/` ([README](specifications/README.md)) | Rules, loaded on demand |
| `docs/` ([README](docs/README.md)) | Approvals, validation, backlog, limitations, wiki source, archive, proposals |
| `site/` | Public website and Tools Hub, published by `.github/workflows/pages.yml` |
| `.claude/` | The eight slash commands (`commands/`), skills (`skills/`) and permissions (`settings.json`) |
| `.github/` | CI, Pages deploy and the pull request template |
| `inputs/` | Your local drop folder (ignored by Git) |
| `engagements/` | Local engagements; only the synthetic demo is tracked |
| Root files | `CLAUDE.md` and `AGENTS.md` (assistant rules), `CONTRIBUTING.md`, `SETUP.md`, `SECURITY.md`, `CHANGELOG.md`, `requirements.in` and `requirements.lock` |

Update dependencies only after review: edit `requirements.in` and `config/registry/approved-versions.yaml`, regenerate the lock with `uv pip compile requirements.in --generate-hashes -o requirements.lock`, then validate. Roll back by restoring those files and syncing again. To uninstall, delete `.venv`.
