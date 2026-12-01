# 11 Canonical data model and state

Definitive field rules: `engines/model/records.py`. Schema versions `0.1.0` and `0.2.0` (adds optional commercial inputs, which require 0.2.0; 0.1.0 files remain valid).

## Implemented

Engagement, evidence, requirement, clarification, assumption, risk, canonical version, manifest. Approval, artifact and validation result have schemas; the estimate pipeline writes an artifact record for each workbook. Commercial inputs are canonical from schema 0.2.0.

Rules: unknown fields and type coercion rejected; timestamps carry a time zone; IDs unique; one engagement per version; evidence and requirement references resolve; requirements need evidence; compliance claims need a response; input-file evidence is hashed and re-checked.

## Deferred

| Release | Entities |
|---|---|
| 0.2 | WBS, task, dependency, tower and project code, role, individual position and person, calendar, assignment, migration wave, benchmark, rate card, cost, revenue, scenario, billing milestone |
| 0.3 | Customer detail, compliance matrix, scope and workload, architecture component, ADR, exclusion, deliverable, acceptance criterion |

Money will use `Decimal` stored as strings, with currency and units explicit. Trace chain to enforce: requirement, compliance, architecture, WBS, task, effort, assignment, cost, price, deliverable, acceptance, approval.

## Storage

```text
engagements/<id>/
  manifest.json        current version, hash, state
  canonical/v0001.json immutable versions, each naming its parent hash
  inputs/ evidence/ approvals/ validation/ outputs/internal/ outputs/customer/
```

A version is created exclusively; the manifest is replaced atomically. If a crash separates the two, `EngagementStore.recover()` adopts the orphan after checking its parent. An unsupported `schema_version` is rejected; a migration tool is required before the version changes.

## State

draft, discovery, requirements-validated, architecture-proposed, architecture-approved, estimate-drafted, staffing-validated, commercial-review, commercial-approved, documents-generated, quality-review, release-approved, released, superseded.

0.1 only stores the state and returns to draft on every new version. Transitions, blockers, checkpoints and dependent-artifact invalidation arrive in 0.3.

## Retention

Synthetic only; no retention requirement yet.
