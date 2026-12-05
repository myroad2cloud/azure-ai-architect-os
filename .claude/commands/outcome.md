---
description: Record what happened to a bid, against the snapshot it came from
argument-hint: "--snapshot SNAP-001 --result won|lost|no-decision|withdrawn [--note TEXT] [--list]"
---

# /outcome

Keep a plain record of the result of a bid.

## Who it is for
A person who learned the result of a bid and wants it linked to the exact snapshot and files that went out.

## Reads
- The named snapshot and the export records for it.

## Writes
- One new entry in the engagement's `outcomes.json`: id, snapshot id and hash, result, the typed note, the file names, the time.
- It changes no estimate, rate, rule or snapshot.

## Steps
1. Read `$ARGUMENTS`. With `--list`, show the outcomes already recorded and stop.
2. Ask the person for the snapshot id, the result (won, lost, no-decision or withdrawn) and an optional note of up to 500 characters. Use only what they say. Never infer a result.
3. Run the entry point below.
4. Show the recorded entry. Remind the person that the record is for their memory only and feeds nothing into any estimate.

## Calls
```
.venv\Scripts\python.exe -m engines.workbench outcome --id my-bid --snapshot SNAP-001 --result won --note "Short note typed by the person"
.venv\Scripts\python.exe -m engines.workbench outcome --id my-bid --list
```

## Stop
Stop after recording or listing. Do not suggest changing a price or a rate because of a result.

## A person decides
The result and the wording of the note. The assistant writes down what it is told.
