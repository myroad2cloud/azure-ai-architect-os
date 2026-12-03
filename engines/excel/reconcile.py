"""Compare a recalculated workbook with engine results."""

from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

from engines.excel.workbook import WorkbookData

ERRORS = ("#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#N/A", "#NUM!", "#NULL!", "#SPILL!", "#CALC!")


def reconcile(recalculated: Path, data: WorkbookData) -> list[str]:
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

    summary = data.summary
    expected = {
        ("Pricing", "B2"): summary.delivery_cost,
        ("Pricing", "B3"): summary.contingency,
        ("Pricing", "B4"): summary.total_cost,
        ("Pricing", "B5"): summary.target_price,
        ("Pricing", "B7"): summary.tm_revenue,
        ("Summary", "B2"): summary.unique_positions,
        ("Summary", "B3"): summary.peak_headcount,
        ("Summary", "B4"): summary.committed_days,
        ("Summary", "B5"): summary.productive_hours,
        ("Summary", "B6"): summary.assigned_hours,
        ("Summary", "B7"): summary.unused_hours,
        ("WBS", f"I{len(data.work.tasks) + 2}"): data.work.total_hours,
    }
    for position_row, item in enumerate(data.schedule.positions, start=5):
        status = values["Loading"][f"D{position_row}"].value
        want = "VALID" if any(item.weeks) else "UNASSIGNED"
        if status != want:
            problems.append(f"{item.position_id}: workbook status {status}, expected {want}")
    for week, headcount in enumerate(summary.weekly_headcount, start=2):
        expected["Weekly", f"C{week}"] = headcount
    for (sheet, cell), want in expected.items():
        got = values[sheet][cell].value
        if not isinstance(got, int | float) or abs(Decimal(str(got)) - Decimal(want)) >= Decimal("0.005"):
            problems.append(f"{sheet}!{cell}: workbook {got}, engine {want}")
    for row in values["Validation"].iter_rows(min_row=2, max_col=4):
        if row[3].value == "FAIL":
            problems.append(f"workbook validation failed: {row[0].value}")
    return problems
