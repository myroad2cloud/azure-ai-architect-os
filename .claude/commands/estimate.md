---
description: Run the estimate and report the solver status honestly
argument-hint: "[--id ENGAGEMENT] [--time-limit SECONDS] [--no-scenarios]"
---

# /estimate

Run the existing scheduler and pricing for the engagement. The code calculates; this command only starts it and reports.

## Who it is for
A person whose intake is committed and whose design decisions are made.

## Reads
- The engagement's committed canonical version and its confirmed assumptions.

## Writes
- A new estimate record and workbook in the engagement's `outputs/internal` folder, and a job record.
- Nothing if the run fails. Earlier results are kept.

## Steps
1. Read `$ARGUMENTS`. The default time limit is 60 seconds per stage. A full-size bid can need 300 to 900 seconds, and scenarios take several times longer. Tell the person this before a long run.
2. Run the entry point below and wait. Run nothing else at the same time, because the solver fails under heavy CPU load.
3. Report the solver status in plain words: feasible-not-proven-optimal means a plan was found, not that it is the best one. Report a failure exactly as printed.
4. Show the peak team, the number of positions, the weeks, and each scenario with its method.
5. Never round, restate or improve a figure. Quote the numbers the entry point printed.

## Calls
```
.venv\Scripts\python.exe -m engines.workbench estimate --id my-bid --time-limit 60
```

## Stop
Stop after reporting one run. Do not change an input to make the result look better, and do not re-run with different settings unless the person asks.

## A person decides
Whether the result is acceptable, whether to run longer, and whether to change an assumption. A result is a draft, not an agreed estimate.
