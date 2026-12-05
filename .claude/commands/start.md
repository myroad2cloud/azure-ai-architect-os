---
description: A guided first run on made-up files, in a throwaway engagement
argument-hint: "[--id ENGAGEMENT] [--time-limit SECONDS]"
---

# /start

See the whole workflow work once, on made-up files, before you use your own. Synthetic data only.

## Who it is for
A person who has just cloned the project and wants proof that the setup works, or wants to see what the output looks like.

## Reads
- The setup: the Python version, the scheduler library and the solution pack.
- The made-up bundle, which the code builds in a temporary folder. The files in `inputs/` are not read.

## Writes
- One new engagement under `engagements/<id>/` (default `first-run`, gitignored). An existing engagement is never changed.
- Nothing else. The temporary bundle is removed when the run ends.

## Steps
1. Read `$ARGUMENTS`. The default id is `first-run`. Do not use `synthetic-demo`.
2. Tell the person this is a demo on made-up files, and that it takes about a minute because the scheduler runs.
3. Run the entry point below.
4. Show the setup checks, what was read (the scanned file is reported as needing OCR), the solver status word for word, and the list of blockers.
5. Say plainly that the script marked every suggestion as accepted for this demo only. On a real bid a person decides each one, and the blockers show why the draft is not ready to issue.
6. Tell the person where the files are, and that `/reset` clears the engagement after they type a phrase.

## Calls
```
.venv\Scripts\python.exe -m engines.workbench start
.venv\Scripts\python.exe -m engines.workbench start --id demo-run --time-limit 15
```

## Stop
Stop after showing the result of one call. Do not run `/reset`, do not run any other command, and do not describe the draft as approved or ready. If a setup check fails, report it and stop.

## A person decides
Whether the output is useful, and when to clear the engagement. Nothing here is approved or reviewed.
