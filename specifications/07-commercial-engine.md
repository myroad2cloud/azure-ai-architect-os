# 07 Commercial engine

Code: `engines/commercial/`. Decimal arithmetic; inputs come from the canonical version.

| Figure | Rule |
|---|---|
| Position cost | day rate x committed working days, rounded half up to cents |
| Delivery cost | sum of rounded position lines |
| Idle cost | each line x unused productive hours / productive hours |
| Contingency | delivery cost x rate, rounded once |
| Fixed price | total cost / (1 - target margin). A margin, not a markup |
| T&M revenue | assumes every committed day is billable; for comparison only |
| Margin | (revenue - cost) / revenue; undefined when revenue is zero |

Committed days include approved leave and exclude public holidays (policy ILL-001). Over-assignment is an error. A time-and-materials margin below the floor raises a warning; nothing is silently adjusted.

## Scenarios

Baseline; cost rates +5% (the baseline plan repriced); productivity 0.70; migration four weeks later; quantities +10%. The last three are rescheduled under the same hard constraints and may be infeasible. Cost-optimised, accelerated, throughput and currency scenarios are not implemented.

## Not covered

Azure consumption, travel, licences, suppliers, taxes, escalation, discounts, minimum billing, revenue recognition, invoicing, cash flow, tower allocation and commercial approval workflow.
