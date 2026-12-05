# 08 Excel engine

Code: `engines/excel/`, `scripts/recalculate.ps1`. XlsxWriter writes; openpyxl reads.

## Workbook (internal only)

ReadMe, Summary (with headcount chart), Inputs, WBS, Loading (0/1 per position and week, continuity formula, heatmap as Gantt), Weekly (and monthly), Pricing, Scenarios, Validation, Meta. No macros, hidden sheets or external links. Sheets are protected without a password: this prevents accidents, not tampering.

Files are named `estimate-v<version>-<input hash>`, so changed input files never overwrite an estimate.

Engine results are authoritative. Formulas have no cached values, so they must be calculated:

```powershell
pwsh scripts/recalculate.ps1 <workbook.xlsx> <calculated.xlsx>
.venv\Scripts\python.exe -m engines.pipeline verify synthetic-demo <calculated.xlsx>
```

If Excel is unavailable, report recalculation as NOT RUN.

## Resource loading (RL) workbook

Code: `engines/rl/`. `python -m engines.pipeline rl synthetic-demo` writes `rl-v<version>-<input hash>-<profile hash>`, built from the stored estimate so it cannot disagree with it. Layout follows the generic RL template: phases and activities with a weekly Gantt in four-week periods, one row per position (position ID, service line, level, onsite or offshore) with 1 or blank per week, Total FTE, man-months, peak FTE, person-weeks, location shares, volumetrics, scope, and a utilisation block comparing allocated time with planned work. Sheets: RL, Scope & Assumptions, Checks, Meta. Effort only: no rates, prices or margins.

Role labels, service lines, levels (SM, M, SA, A) and Gantt colours come from `config/registry/synthetic-rl-profile.yaml`. They are presentation labels, made up, accepted for the demo by the owner (APR-012), and never change effort or cost. The Scope sheet is derived from the assumptions and work breakdown; anything not derivable (customer responsibilities, security and data handling, third-party dependencies, change control) is stated as not yet defined, never invented. Recalculate and verify with `verify-rl`, which also compares weekly FTE with the engine. The RL is internal; there is no customer export.

## Import

Allowed cells: contingency, target and minimum margin, and cost and bill rates on Inputs. The workbook must name the current engagement, version, content hash and input-file hash. Every other cell value and formula is compared with a fresh build; any difference rejects the file. Values must be plain non-negative numbers with limited decimals. A change creates a new canonical version, returns the engagement to draft and makes earlier approvals and estimates stale. Re-run `estimate` to reschedule. Formatting changes are ignored.

## Not covered

Customer export, currencies, multi-year cost, sensitivity tables, milestone billing, RACI and importing anything except the listed inputs.
