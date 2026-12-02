# 06 Staffing hard constraints

These override templates, skills and optimisation preferences. Source: private source brief section 9 and APR-001. Validator: `engines/staffing/`.

| Rule | Violation code | State |
|---|---|---|
| One row and unique ID per position (`MIG-ENG-01`) | `BAD_ID`, `DUPLICATE_ID` | Enforced |
| A value in every slot | `MISSING_VALUE`, `WRONG_LENGTH` | Enforced |
| Value is the integer 0 or 1 | `NOT_INTEGER`, `NOT_BINARY` | Enforced |
| At most one continuous block | `INTERMITTENT` | Enforced |
| No split across positions | `SPLIT_ACROSS_POSITIONS` | Enforced |
| Weekends, holidays and leave change capacity, not continuity | none | Calculated |
| Qualified, available, no overlap for a named person | `UNQUALIFIED`, `OUTSIDE_AVAILABILITY`, `PERSON_DOUBLE_BOOKED` | Enforced by the schedule validator; unknown data is reported |
| Dependencies, change windows, minimum duration | `DEPENDENCY`, `CHANGE_FREEZE`, `BELOW_MINIMUM` | Enforced by the schedule validator |

## Split rule (exact test)

For every pair of assigned positions with identical role, tower and skill set: if one block ends before the other starts, with or without a gap, reject the pair. An exception covers exactly the two named positions and needs an approval ID and a reason.

Consequences:

- A ramp where blocks overlap is accepted.
- In staggered waves, the first and last positions are rejected if they never overlap, even when a third position bridges them.
- Skill sets must match exactly. Rewording a skill would avoid the rule, so skills must come from a controlled catalogue before real use.
- The validator checks the form of an approval ID, not that the approval exists.

## Time and capacity

A scheduled plan uses one slot per calendar day, so a block covers its weekends. Committed days are the working days inside the block, excluding public holidays and including approved leave. Paid hours = committed days x paid hours per day. Productive hours = available days x paid hours per day x productivity factor. Theoretical demand rounded up is a lower bound only.

Whether public holidays are charged is a commercial policy; the demo values are made up (APR-007).

## Observed cost of the split rule

On the earlier, smaller six-month demo scope (2026-12-01), the best plan found with the rule had delivery cost USD 911,370 and peak headcount 33. The same inputs with the rule disabled gave USD 846,670 and peak 23. Neither cost is proven optimal (gaps about 10% and 2%), so the difference of about 7% is indicative. The rule makes all positions of a role share a week, which creates a peak. Changing it needs a new approval.
