# Documentation index

Synthetic data only. Start with the first two rows in a new session.

| Folder or file | What it holds | Status |
|---|---|---|
| [workbench/OWNER-REVIEW-0.3.md](workbench/OWNER-REVIEW-0.3.md) | What the owner must review for release 0.3 | Current |
| [validation/release-0.3.md](validation/release-0.3.md) | Gate and eval evidence for 0.3 (also 0.1, 0.2, SBOM) | Current |
| [workbench/](workbench/) | Workbench README and baseline map | Current |
| [hub/](hub/) | Pre-Sales Tools Hub: wireframes, baseline map, final report | Current |
| [approvals/](approvals/) | Approval records APR-001 to APR-015 (written by a person) | Record |
| [wiki/](wiki/) | Source of the GitHub wiki | Current |
| [backlog.md](backlog.md), [limitations.md](limitations.md) | Open work and known limits | Current |
| [design-references.md](design-references.md) | Design sources the owner named | Reference |
| [assets/](assets/) | Shared pictures (kept byte-identical with `site/`) | Reference |
| [proposals/](proposals/) | Ideas for the owner. Nothing here is built or approved | Proposal |
| [archive/](archive/) | Written before the 0.3 merge; out of date, kept as history | History |
| [phase0/](phase0/) | Phase 0 decision package and evidence | History |

## Repository map

| Path | Purpose |
|---|---|
| `engines/` | Deterministic code: model, storage, staffing, scheduling, commercial, estimation, Excel, deck, workbench |
| `config/` ([README](../config/README.md)) | `packs/` versioned solution packs, `registry/` reference data, `schemas/` JSON schemas, `workflows/` command routing |
| `fixtures/` | Synthetic test and demo data |
| `tests/` | Unit, integration and eval tests |
| `scripts/` | Gates, guards and build scripts |
| `specifications/` | Requirements and design specifications |
| `site/` | GitHub Pages demo and Tools Hub |
| `engagements/`, `inputs/` | Local engagement data and the drop folder (ignored by Git except the demo) |
| `.claude/`, `.github/` | Slash commands, skills, permissions; CI and Pages |

Folders such as `engines/`, `tests/`, `scripts/`, `site/` and `config/` are pinned by tests, guards and CI by exact path. Move them only with those files in the same change.
