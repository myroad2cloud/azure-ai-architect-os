---
description: Show the facts and let a fresh reviewer agent critique the draft pack and claims
argument-hint: "[--id ENGAGEMENT] [--snapshot SNAP-001] [--audience internal|customer] [--checklist]"
---

# /review

Put the checks next to a second opinion. The checks are code. The second opinion is advice.

## Who it is for
A person who has run `/export` and wants to know what stands between the draft and an issue.

## Reads
- The saved snapshot: readiness, blockers, claim verdicts and who reviewed each claim, and open gaps.
- The draft files named in the export folder, only if the reviewer needs them.

## Writes
- Only with `--checklist`: a reviewer checklist file in the engagement's `outputs/reviews` folder. It is unsigned and is not a record of any decision.

## Steps
1. Read `$ARGUMENTS`. Run the entry point below to print the facts.
2. Show the facts exactly as printed: status, every blocker, every claim with its verdict and reviewer kind, and every open gap.
3. Start one reviewer agent with a fresh context. Give it the printed facts inline, and tell it: it may read and comment only, it may not write files, run commands or change anything, and its output is advice.
4. Ask the reviewer for: claims that look overstated, requirements with no traced decision, wording that promises more than the evidence supports, and anything the facts leave unexplained.
5. Show the reviewer's findings in a separate section, labelled as an AI reviewer, next to the printed facts. Do not merge the two or soften a blocker.

## Calls
```
.venv\Scripts\python.exe -m engines.workbench review --id my-bid
.venv\Scripts\python.exe -m engines.workbench review --id my-bid --snapshot SNAP-001 --audience customer --checklist
```

## Stop
Stop after showing the facts and the reviewer's findings. Do not fix, re-export or record anything on the person's behalf.

## A person decides
Whether each blocker is cleared, whether a claim is verified, and whether to issue. An AI review is never an approval, and no sign-off is written here.
