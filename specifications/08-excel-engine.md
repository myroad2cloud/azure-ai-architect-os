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

## Import

Allowed cells: contingency, target and minimum margin, and cost and bill rates on Inputs. The workbook must name the current engagement, version, content hash and input-file hash. Every other cell value and formula is compared with a fresh build; any difference rejects the file. Values must be plain non-negative numbers with limited decimals. A change creates a new canonical version, returns the engagement to draft and makes earlier approvals and estimates stale. Re-run `estimate` to reschedule. Formatting changes are ignored.

## Not covered

Customer export, currencies, multi-year cost, sensitivity tables, milestone billing, RACI and importing anything except the listed inputs.
