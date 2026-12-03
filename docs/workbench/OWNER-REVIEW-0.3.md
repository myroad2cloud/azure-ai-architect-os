# Owner review pack: releases 0.2 and 0.3

Prepared by an AI assistant on 2026-12-03 for the owner. This is not an approval and not a review result. The decision columns are blank on purpose; only the owner fills them in. Synthetic data only.

## What exists today

- Release 0.2: estimation core (work breakdown, scheduler, independent validator, costs, margins, scenarios, Excel, controlled import, resource-loading workbook, solution deck). Built and self-tested.
- Release 0.3: Azure Pre-Sales Workbench, a local web app (intake, design, estimate, read-only Microsoft Learn research, bid-pack export, human review path). Built and self-tested.
- Evidence: five local gates PASS (lint, tests, workspace, secrets, dependency audit); evals E01 to E13 PASS. Detail: `docs/validation/release-0.3.md`.
- Live demo site (made-up data): https://myroad2cloud.github.io/azure-ai-architect-os/

## What it does not do (say this when sharing)

- No model-based extraction and no OCR; reading is rule-based.
- No live price ingestion; all rates are made up.
- No in-app approval workflow; approvals are records a person writes by hand. A person can still tick the review box through the API, so the control is the screen plus the audit log, not proof of identity.
- Single local user, no hosting.
- Word and PowerPoint files were checked by LibreOffice rendering only, never opened in Microsoft Office.
- GitHub shows no automated checks on the pull request; the local gates were the only evidence.
- Nothing has been independently reviewed. The merge was not a review.

## Open decisions

| # | Decision | Options and effect | Recommendation | Owner decision | Date |
|---|---|---|---|---|---|
| 1 | Licence | (a) None: all rights reserved, others may not reuse the code. (b) A permissive licence such as MIT or Apache-2.0: others may reuse it. (c) Keep private. The site footer currently says no licence is chosen. | Keep (a) until you confirm your employer has no claim on the work. Check your employment terms before choosing (b). This is not legal advice. | | |
| 2 | GitHub repository description | Short text shown on the repo page. Blank today. Public wording, so it should say "synthetic data only, in development, personal project, not affiliated with Microsoft or an employer". | Use the wording in the left column. | | |
| 3 | Publish a sample workbook | Yes: visitors can see an output. No: the site shows only text and pictures. A workbook must be built from the made-up demo data and scanned for internal fields first. | Not yet. Decide after item 6. | | |
| 4 | Keep `Prompt/` out of Git | Out: your prompts stay private. In: they become public history. | Keep out. | | |
| 5 | Paid-holiday option in the engine | Today holidays reduce capacity only. An option would let a project pay for holidays inside a block. Changes costs, so needs tests and your approval. | Leave for release 0.4. | | |
| 6 | Design acceptance of the infographic and sales visuals | Accept as they are, or list changes. Review them in the bid-pack export. | Review in the workbench demo before showing anyone outside. | | |
| 7 | `/strawman` command | The `consulting-slide-architect` skill mentions it but defines nothing. Define it, or remove the mention. | Remove the mention until a use is agreed. | | |
| 8 | Owner review of releases 0.2, 0.3 and APR-015 | Accept, accept with changes, or reject. Nothing in 0.4 starts before this. | Review the workbench demo and `docs/validation/release-0.3.md`. | | |

## How to see it in ten minutes (Windows)

1. `.venv\Scripts\python.exe -m engines.workbench demo`
2. `.venv\Scripts\python.exe -m engines.workbench serve`
3. Open `http://127.0.0.1:8780/` and walk Intake, Design, Estimate, Research and Review.

Estimating inside the app runs the scheduler and takes minutes. Close other heavy programs first.

## Before sharing with a manager

- Show the live site and the workbench demo. Say clearly it is a personal project with synthetic data.
- Do not show any real customer, rate card, inventory or RFP. None is in the repository.
- Do not describe any output as approved, quoted or reviewed by a person unless you have done that review.
