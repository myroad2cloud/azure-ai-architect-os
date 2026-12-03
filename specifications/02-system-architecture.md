# 02 System architecture

```mermaid
flowchart LR
  U[Human] --> C[Claude Code: interpret and propose]
  C --> V[Schema and evidence validation]
  V --> S[(Canonical version N)]
  U -- approval bound to content hash --> S
  S --> E[Schedule and commercial engines: 0.2]
  E --> G[Generators: 0.2 and 0.4]
  G --> Q[Release gates]
  Q --> U
```

Implemented: validation and canonical storage (0.1); scheduling, commercial, Excel, resource loading and solution deck generation for the demo (0.2, with the deck from 0.4). Approvals workflow, other generators and release gates are design.

## Decisions

| Decision | Reason | Revisit when |
|---|---|---|
| Local files with immutable JSON versions | Simple, diffable, no service to secure | Concurrent users or query needs appear |
| Pydantic models are the source of the JSON Schemas | One definition; a test fails if they drift | A non-Python producer is added |
| Commands become project skills in `.claude/skills/` | Supported mechanism | Each release |
| Two subagents first: read-only reviewer and researcher | Other roles are instructions, not processes | A role needs separate context |
| One generator per format: XlsxWriter (write), openpyxl (import), python-pptx, python-docx | Avoid duplicate stacks | A format need is unmet |
| CP-SAT plus an independent plain-Python validator | The solver is never its own proof | 0.2 |
| No third-party plugins in 0.1 | Unreviewed hooks and overlap | A release shows a specific need |

## Logical roles

Orchestrator (primary session), research analyst, solution architect, engineering specialist, delivery estimator, commercial and FinOps, document and design, quality reviewer. No subagent definitions exist yet; each needs scope, schemas, tools, boundaries and acceptance criteria before it is added.
