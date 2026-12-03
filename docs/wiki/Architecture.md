# Architecture

```mermaid
flowchart LR
  U[Person] --> C[AI: interpret and propose]
  C --> V[Schema and evidence checks]
  V --> S[(Versioned record)]
  U -- approval of one exact version --> S
  S --> E[Scheduling and costing]
  E --> G[Excel, Word, deck and bid pack]
  G --> Q[Release gates]
  Q --> U
```

## Principles

- The versioned record is authoritative, not a spreadsheet or slide.
- Calculations are done by code that can be tested and repeated.
- Missing data stays unresolved or labelled provisional.
- Any new version returns the engagement to draft, so earlier approvals no longer apply.

## Parts

| Part | Folder | State |
|---|---|---|
| Record model | `engines/model` | Working |
| Storage | `engines/storage` | Working |
| Validation | `engines/validation` | Working |
| Staffing rules | `engines/staffing` | Working |
| Estimation and scheduling | `engines/estimation`, `engines/scheduling` | Working, weekly model |
| Commercial and Excel | `engines/commercial`, `engines/excel` | Working |
| Resource loading and deck | `engines/rl`, `engines/deck` | Built, awaits owner review |
| Pre-Sales Workbench (local web app) | `engines/workbench` | Built, awaits owner review |

Detail: [system architecture](https://github.com/myroad2cloud/azure-ai-architect-os/blob/main/specifications/02-system-architecture.md) and [data model](https://github.com/myroad2cloud/azure-ai-architect-os/blob/main/specifications/11-canonical-data-model.md).
