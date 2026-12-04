# Pre-Sales Tools Hub: wireframes

Date: 2026-12-04. Low-fidelity, text only. They fix content order, primary actions, navigation between tools and the important empty and error states. Synthetic data only. Keeps the site's dark visual identity from `site/styles.css`; tables and evidence sit on lighter, readable surfaces.

Common rules for every screen:
- Status is never colour alone: each status has a word and an icon.
- One snapshot ID is shown wherever a figure or file appears (`SNAP-002`, canonical v3).
- Every action carries one of three labels: **Runs in your browser**, **Downloads a sample**, **Needs the local workbench**.
- Keyboard: skip link, visible focus, one tab stop per control, no keyboard traps.
- Relative links under `/azure-ai-architect-os/`. No user text in URLs.

URLs (stable, shareable):

| Page | URL |
|---|---|
| Home | `index.html` |
| Tools directory | `tools/index.html` |
| RFP-to-Estimate Explorer | `tools/explorer.html` (deep link `#REQ-007`) |
| Resource Loading Checker | `tools/checker.html` |
| Azure Claim Review Demo | `tools/claims.html` (deep link `#CLM-005`) |
| Sample pack | `tools/pack.html` |
| Evidence | `evidence.html` |

## 1. Homepage

Desktop (1280):

```
[Logo]  What it does | Tools | See it | Status | Evidence                 [Run it]
------------------------------------------------------------------------------------
 In development. Not production ready. Synthetic data only.
 From a client brief to a costed Azure plan, checked and traceable.
 A local tool for Azure pre-sales teams. The demo data is made up.
 [Explore a sample Azure bid]  [Browse tools]
 (hero: Explorer preview, not a screenshot of the workbench)
------------------------------------------------------------------------------------
 THREE TOOLS, TRY THEM HERE
 [Explorer]            [Resource Loading Checker]   [Claim Review Demo]
  one line + tag        one line + tag               one line + tag
  Runs in browser       Runs in browser              Reviews sample evidence
------------------------------------------------------------------------------------
 Four steps, one screen each (existing)   ...   Why it is different (existing)
 Run it on your Windows PC (existing: local workbench setup guide, linked from every tool)
 Status (existing)
```

Mobile (390): one column. Order: pill, headline, lead, **Explore a sample Azure bid**, **Browse tools**, three tool cards stacked, existing sections. The nav collapses to a wrapping row (no script needed).

Empty and error states: none on this page (static).

## 2. Tools directory

```
Tools
Pick a starting point.
+------------------------+ +-----------------------+ +------------------------+
| RFP-to-Estimate        | | Resource Loading      | | Azure Claim Review     |
| Explorer               | | Checker               | | Demo                   |
| Follow a requirement   | | Edit a staffing plan  | | See the source, the    |
| into a gate, a cost    | | and check it.         | | conditions and the     |
| line and a file.       | |                       | | proposed wording.      |
| [Runs in your browser] | | [Runs in your browser]| | [Review sample evidence]|
| [Open]                 | | [Open]                | | [Open]                 |
+------------------------+ +-----------------------+ +------------------------+
 Also: [Sample pack: Word, Excel, PowerPoint, picture, ZIP]  [Run it locally]
 Not yet built (next increments): Answer Library, Bid Review Board, Opportunity Brief, Bid readiness
```

Mobile: cards stack in the order above.
Empty/error: if a tool page fails to load its data, that page shows its own recovery panel (see below). The directory itself is static and always works.

## 3. RFP-to-Estimate Explorer

Desktop:

```
Tools > Explorer                                  Snapshot SNAP-002, canonical v3  [Draft]
Result first: [Requirement REQ-007]  [Gate G4: delivery director]  [63 positions, peak 26]
------------------------------------------------------------------------------------
 Pick a requirement (list, 12 rows; status words; two are marked "Traced" / "Missing link")
 > REQ-007 The Supplier should provide a pilot wave of 20 virtual machines...  Traced
   REQ-011 Backups must be retained for 30 days.                              Missing link
------------------------------------------------------------------------------------
 Chain (left to right on desktop, top to bottom on mobile)
 [1 Requirement and source] -> [2 Architecture decision] -> [3 Gate and owner]
 -> [4 Work package] -> [5 Staffing] -> [6 Estimate line] -> [7 Artifact]
 Each step: exact wording or record, where it came from, review status, "open" link.
 A missing step shows: "No work package, gate or estimate line is recorded for REQ-011."
 and the action "Ask in clarification" is labelled as a note only.
------------------------------------------------------------------------------------
 Scenario panel: changed input | method (Repriced, same plan / Reoptimized) | solver status |
 run settings (solver, seed, time per stage) | figure + unit
 Links: [Staffing for these positions -> Checker] [Related claim -> Claim Review]
 Downloads for this snapshot: description, format, snapshot ID, status (Draft) [Download]
```

Mobile: summary chips, then requirement picker as a single select list, then the chain as a vertical stepper.

Empty and error states:
- Fixture not found or wrong version: "The sample data could not be loaded (unsupported version). [Reload] [Back to Tools]".
- A requirement with no record at all in the URL: "No requirement with that ID. [See all requirements]".
- A download that is withheld by a release check: "This file is withheld: <reason>. The other files are unaffected."

## 4. Resource Loading Checker

Desktop:

```
Tools > Checker                         [Published scenario | Your sandbox edits]  [Reset]
Result first: Peak concurrent headcount 2  |  Peak weeks W3, W4  |  Assigned positions 2
Status: Valid staffing grid (checks identity, 0 or 1, one block, duplicates).
        Not the same as a feasible delivery schedule: the Python solver decides that.
------------------------------------------------------------------------------------
 Timeline chart (labelled bars, text alternative table below it)
 Holiday or reduced-capacity weeks are shown as a separate hatched band, not as staffing.
------------------------------------------------------------------------------------
 Editable grid:  Position       Role        W1  W2  W3  W4  W5
                 A01 Azure Architect  [Unassigned][Assigned][Assigned][Assigned][Unassigned]
                 T01 Terraform Eng.   [Unassigned][Unassigned][Assigned][Assigned][Assigned]
 Weekly headcount: 0, 1, 2, 2, 1   by role: ...
 Problems (if any): "Azure Architect A01 has an assignment gap in W3. A position must have
 one continuous staffing block."  Valid result withheld until fixed.
 [Load practice example] [Load published scenario] [Download sample CSV]
```

Mobile (390): the grid becomes a per-position card with the weeks as a row of toggles that scrolls sideways inside the card only. Summary above, problems directly below the affected position.

Empty and error states:
- No positions: "Add a position or load the practice example."
- Malformed or duplicate ID, fraction, negative value: the affected position and week are named and the valid status is withheld.
- Fixture missing: recovery panel with [Reload] and [Use the practice example].
- The note "Your edits stay in this page and are not sent anywhere. [Reset]" is always visible.

## 5. Azure Claim Review Demo

Desktop:

```
Tools > Claims                                   Snapshot SNAP-002  [AI draft, not a person's review]
Result first: 5 claims: Contradicted 2 | Verified with conditions 2 | Unverified 1
------------------------------------------------------------------------------------
 List (left)                         | Detail (right)
 CLM-001 Contradicted                | Original wording + where it appeared
 CLM-002 Verified with conditions    | Verdict + short reason
 CLM-003 Contradicted                | Microsoft Learn article, section, date checked
 CLM-004 Verified with conditions    | Applicability: region, SKU, feature status, deployment, version
 CLM-005 Unverified                  | Conditions next to the verdict
                                     | Proposed wording, or the question still open
 [Review sample evidence]  [Run a live lookup locally -> Needs the local workbench]
```

Mobile: list first, selecting a claim opens the detail below it with a [Back to list] link.

Empty and error states:
- Unverified claim: the verdict is shown as **Unverified** with the open question and no proposed wording presented as fact.
- No evidence available for a claim: "No source was fetched. Verdict stays Unverified."
- Fixture missing: recovery panel as above.
- The live lookup button is a link to the local setup guide. The page makes no outbound request.

## 6. Sample pack page

```
Tools > Sample pack                              Snapshot SNAP-002  [Draft files]
Result first: 5 files + 1 ZIP, all from one saved snapshot. Word and PowerPoint were not
opened in Office; they were checked structurally and rendered with LibreOffice.
 Each row: What it shows | Format | Snapshot | Status | Size | [Download]
 Solution proposal (DOCX) | Resource-loading estimate (XLSX) | Customer presentation (PPTX)
 Infographic (SVG) with text equivalent | Sales visual aid (PPTX or PNG) | Complete pack (ZIP + manifest)
```

Empty and error states: a withheld file shows "Withheld by a release check" with the reason. The page keeps the other files available.

## Navigation between tools

Explorer step "Staffing" links to the Checker with the position IDs in the fragment (`checker.html#MIGR-ENGI-01`). Explorer step "Related claim" links to `claims.html#CLM-00x`. Claims list "Affects" links back to the Explorer work package. Every tool page has the same strip: Home, Tools, the other two tools, Run it locally.
