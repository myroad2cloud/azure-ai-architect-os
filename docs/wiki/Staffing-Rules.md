# Staffing rules

These are hard constraints. They are never relaxed to lower an estimate.

| Rule | Checked today |
|---|---|
| One row and unique identifier per position | Yes |
| Allocation is the whole number 0 or 1 | Yes |
| One continuous block per position | Yes |
| No split across two identifiers for the same role, skills and tower without an approved exception | Yes |
| Holidays and leave change capacity, not continuity | Yes |
| Role qualification, availability, named-person overlap, dependencies, change windows, minimum duration | Yes, in the schedule validator |

## Examples

| Allocation | Result |
|---|---|
| `0,1,1,1,0` | Accepted |
| `0,0,0` | Accepted: unassigned candidate |
| `1,1,0,1,1` | Rejected: interrupted |
| `0.5,1,1` | Rejected: fractional |
| `-1,1,1` | Rejected: not 0 or 1 |

## Idle time

If a specialist is needed in weeks 1 to 2 and 5 to 6, the same person is committed for weeks 1 to 6. With five working days a week and no holidays that is 30 committed days, of which 10 are unused, and all 30 are costed.

## A consequence to expect

In staggered waves, two positions with the same role, skills and tower whose blocks never overlap are rejected, even if a third position bridges them.

Detail: [specification 06](https://github.com/myroad2cloud/azure-ai-architect-os/blob/main/specifications/06-staffing-hard-constraints.md).
