"""Compare a recalculated RL workbook with the stored estimate."""

from pathlib import Path

from openpyxl import load_workbook

from engines.excel import WorkbookData
from engines.excel.reconcile import ERRORS


def reconcile_rl(recalculated: Path, data: WorkbookData) -> list[str]:
    """Return problems. The file must have been saved by an application that calculated its formulas."""
    values = load_workbook(recalculated, data_only=True)
    formulas = load_workbook(recalculated, data_only=False)
    problems: list[str] = []
    for sheet in formulas.worksheets:
        for row in sheet.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and cell.value.startswith("="):
                    result = values[sheet.title][cell.coordinate].value
                    if result is None and '""' not in cell.value:
                        problems.append(f"{sheet.title}!{cell.coordinate} has no calculated value")
                    elif isinstance(result, str) and result in ERRORS:
                        problems.append(f"{sheet.title}!{cell.coordinate} is {result}")
    if problems:
        return problems[:20]

    for row in values["Checks"].iter_rows(min_row=2, max_col=4):
        if row[3].value == "FAIL":
            problems.append(f"workbook check failed: {row[0].value}")
    sheet = values["RL"]
    total = next((r for r in sheet.iter_rows(max_col=1) if r[0].value == "Total (FTE)"), None)
    if total is None:
        return [*problems, "RL has no Total (FTE) row"]
    for week, want in enumerate(data.summary.weekly_headcount):
        got = sheet.cell(row=total[0].row, column=6 + week).value
        if got != want:
            problems.append(f"week {week + 1}: RL shows {got} FTE, engine {want}")
    return problems
