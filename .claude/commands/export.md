---
description: Save a snapshot and build the draft pack with the release checks
argument-hint: "[--id ENGAGEMENT] [--audience internal|customer]"
---

# /export

Save the engagement as a snapshot and build the draft files from it.

## Who it is for
A person with a current estimate who wants the Word, Excel, PowerPoint, picture and ZIP drafts.

## Reads
- The engagement's committed version, estimate, decisions and claim reviews.

## Writes
- An immutable snapshot (an identical one is not saved twice).
- An export folder with the draft files, a manifest and a ZIP. A file that fails its own checks is withheld and the others are kept.

## Steps
1. Read `$ARGUMENTS`. The audience is `internal` unless the person asks for `customer`. A customer export is checked for restricted figures and internal wording.
2. Run the entry point below.
3. Show the snapshot id, each file as ok or withheld with its reason, the folder, and the reasons the pack is not ready to issue.
4. State that these are drafts. The status line says DRAFT, and the files were not opened in Word, Excel or PowerPoint.
5. Point the person to `/review` for a second look. Do not say the pack is ready, final or good to send.

## Calls
```
.venv\Scripts\python.exe -m engines.workbench export --id my-bid --audience internal
```

## Stop
Stop after showing the export. Do not send, share or upload any file, and do not edit a generated file.

## A person decides
Whether to issue the pack. Issue needs a signed record that a person writes by hand and binds to the snapshot. This command never writes one.
