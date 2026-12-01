# Azure AI Architect OS

Release 0.1 foundation, with 0.2 in progress. **Not production ready. Synthetic data only.**

## What works

- Typed canonical records and exported JSON Schemas (`schemas/`).
- Versioned, atomic, engagement-scoped storage with hash checks.
- Validated registries for repositories, sources, dependency versions and routing.
- A synthetic engagement at `engagements/synthetic-demo/`.
- A staffing validator for the hard constraints (`engines/staffing/`).

## What does not exist yet

No workflow commands, subagents, estimation, scheduler, commercials, Excel, PowerPoint or documents. See [docs/backlog.md](docs/backlog.md) and [docs/limitations.md](docs/limitations.md).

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
| `engines/` | Model, storage and validation code |
| `schemas/` | Generated JSON Schemas |
| `registry/` | Candidates, sources, approved versions |
| `workflows/` | Routing definition |
| `specifications/` | Rules, loaded on demand |
| `docs/` | Phase 0 evidence, approvals, backlog, limitations, wiki source |
| `site/` | Public website, published by `.github/workflows/pages.yml` |
| `tests/` | Automated tests |

Update dependencies only after review: edit `requirements.in` and `registry/approved-versions.yaml`, regenerate the lock with `uv pip compile requirements.in --generate-hashes -o requirements.lock`, then validate. Roll back by restoring those files and syncing again. To uninstall, delete `.venv`.
