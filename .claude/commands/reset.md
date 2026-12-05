---
description: Clear the files in inputs/ or one local engagement, after a typed confirmation
argument-hint: "--what inputs|engagement [--id ENGAGEMENT]"
---

# /reset

Wipe local working data. This cannot be undone.

## Who it is for
A person who wants to start over, or to remove files they no longer want on this computer.

## Reads
- The list of what would be removed: names and sizes only.

## Writes
- Deletes the files in `inputs/rfp`, `inputs/supporting` and `inputs/templates`, or one engagement folder under `engagements/`.
- The `inputs/` README and the `.gitkeep` markers stay. The tracked `synthetic-demo` engagement is never touched, and neither is any file that Git tracks or any folder link.

## Steps
1. Read `$ARGUMENTS`. If `--what` is missing, ask the person whether to clear `inputs` or one `engagement`.
2. Run the entry point below without `--confirm`. It lists what would go and deletes nothing.
3. Show the list and the size. Ask the person to read it.
4. If they want to go on, ask them to type the exact phrase the entry point printed. Wait for them to type it themselves. Never type it for them and never fill it in from an earlier message.
5. Run the entry point again with `--confirm` and the phrase exactly as the person typed it.
6. Report what was deleted and what was refused.

## Calls
```
.venv\Scripts\python.exe -m engines.workbench reset --what inputs
.venv\Scripts\python.exe -m engines.workbench reset --what engagement --id my-bid
```

## Stop
Stop after one reset. If the entry point refuses, report the reason and do not look for another way to delete the files.

## A person decides
Whether to delete anything at all, and the confirmation phrase. The assistant never confirms for them.
