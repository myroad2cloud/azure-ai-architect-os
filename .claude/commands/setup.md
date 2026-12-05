---
description: Set up a local engagement and look at the files in inputs/
argument-hint: "[--id ENGAGEMENT] [--title TITLE]"
---

# /setup

Get ready to work on one bid. Synthetic data only.

## Who it is for
A person starting a new synthetic bid, or checking what the workbench already holds.

## Reads
- The files in `inputs/rfp`, `inputs/supporting` and `inputs/templates` (names and sizes only).
- The engagement folder, if it already exists.

## Writes
- The empty `inputs/` folders, if missing.
- A new engagement under `engagements/<id>/` (gitignored), if it does not exist. An existing engagement is never changed.

## Steps
1. Read `$ARGUMENTS`. If there is no engagement id, ask the person for one (3 to 64 lowercase letters, digits and hyphens) and use `my-bid` if they have no preference.
2. Remind the person that this release accepts synthetic data only, and that real customer or personal files must not be placed in this repository's folders.
3. Run the entry point below with the id and title.
4. Show what it found: the files per folder, any file type that will be refused, and the next step it names.
5. If `inputs/` is empty, tell the person to copy their synthetic files there, then stop.

## Calls
```
.venv\Scripts\python.exe -m engines.workbench setup --id my-bid --title "My bid (synthetic)"
```

## Stop
Stop after showing the summary. Do not read the files or run any other command yourself. The next command is `/intake`.

## A person decides
Which files to put in `inputs/` and what to call the engagement. Nothing here is approved or reviewed.
