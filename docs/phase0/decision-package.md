# Phase 0 decision package (2026-12-01)

Outcome: approved as APR-001 ([record](../approvals/APR-001.yaml)).

## Method and limits

Static, keyword-driven scan of selected files at each repository's latest commit; GitHub advisories and release feeds; OSV for candidate packages. No third-party code was run. Not a full code review. No transitive scan of the repositories. Evidence is in [evidence/](evidence/); the scripts are kept as `.txt` for reference. Repository clones were temporary and are not retained.

## Environment

| Area | Found |
|---|---|
| Machine | Windows 11 Home build 26300, 31 GB RAM, 22 logical processors, NTFS project drive |
| Claude Code | npm CLI 2.1.263 (latest then 2.1.333); VS Code extensions 2.1.328 and 2.1.332 |
| Runtimes | Python 3.13.14 (Store), Node 24.19.0, npm 11.17.0, uv 0.13.8, Bun 1.4.2 |
| Tools | Git 2.55, gh 2.100 (not logged in), Terraform 1.15.8, Azure CLI 2.90, azd, Codex CLI 0.169.0 |
| Documents | Excel, PowerPoint, Word 16.0.14334; LibreOffice 26.8; Poppler |
| Missing at discovery | Secret scanners, Docker, WSL, .NET SDK, ortools |
| Claude configuration | No project or managed settings; user-level Playwright MCP; Azure plugin 1.2.40 scoped to another project; local microsoft-foundry skill; synced docx, pptx, xlsx, pdf, skill-creator skills |

## Security findings

1. Native Windows runs commands unsandboxed ([documentation](https://code.claude.com/docs/en/sandboxing)).
2. Read deny rules do not stop a script that opens files itself ([documentation](https://code.claude.com/docs/en/permissions)).
3. Therefore synthetic data only.
4. User-level Playwright MCP was reachable from this project.
5. npm install scripts enabled.

## Repositories

Per-repository classification, commit, licence and advisories: [registry/github-repositories.yaml](../../registry/github-repositories.yaml).

- Essential: Anthropic skills (already available), OR-Tools (0.2).
- Recommended later: Trail of Bits (0.5), HashiCorp (1.0), selected Microsoft skills.
- Rejected: Caveman, the combined frontend marketplace, Remotion skills (no licence file).
- Licence attention: Remotion (company licence over three employees), Trail of Bits (share-alike).
- High advisories, fixed in later versions: GStack, Graphify, Claude-HUD.

## Sources

[Estimation](../../registry/estimation-sources.yaml): all three read at least in part; no template licence stated; ideas only. [Presentation](../../registry/presentation-sources.yaml): Canva and Design Shack unavailable; use all as inspiration only.

## Design

Architecture and data model: [specification 02](../../specifications/02-system-architecture.md) and [11](../../specifications/11-canonical-data-model.md).

- **Scheduler (0.2):** CP-SAT over daily slots; binary commitment with at most one start and one stop; cost first, then idle days, peak headcount and switching. Independent plain-Python validator. "Optimal" only with solver proof.
- **Commercial (0.2):** Decimal, line-level rounding, approved tolerance, no default rates or margins.
- **Excel (0.2):** XlsxWriter writes; openpyxl imports allow-listed cells; installed Excel recalculates with LibreOffice as cross-check; XMATCH to be tested and emitted with the `_xlfn.` prefix.
- **PowerPoint (0.4):** python-pptx native objects; render to PDF and images for inspection.

## Gaps raised in the master prompt

Continuity loophole and part-time costing (decided in APR-001); "delivery risk" and "throughput" undefined; command names may collide with third-party skills.

## Cost and limits

No new licences or Azure spend for 0.1. Model usage not measured.
