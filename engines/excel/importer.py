"""Accept edited input cells from a workbook, and reject every other change."""

import tempfile
from decimal import Decimal
from pathlib import Path
from zipfile import BadZipFile

from openpyxl import load_workbook
from pydantic import ValidationError

from engines.excel.workbook import RATE_HEADER_ROW, SETTING_ROWS, WorkbookData, build_workbook
from engines.model import CommercialInputs, RoleRate


class ImportRejected(Exception):
    """The workbook cannot be imported. Nothing has been changed."""


def _cells(path: Path) -> dict[tuple[str, str], object]:
    try:
        book = load_workbook(path, data_only=False, read_only=False, keep_links=False)
    except (BadZipFile, KeyError, OSError, ValueError) as error:
        raise ImportRejected(f"not a readable xlsx workbook: {error}") from error
    found: dict[tuple[str, str], object] = {}
    for sheet in book.worksheets:
        found[sheet.title, "(sheet)"] = sheet.sheet_state
        for row in sheet.iter_rows():
            for cell in row:
                if cell.value is not None:
                    value = cell.value
                    found[sheet.title, cell.coordinate] = getattr(value, "text", value)
    return found


def _decimal(value: object, places: int, label: str) -> str:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ImportRejected(f"{label} must be a number, not {value!r}")
    number = Decimal(str(value))
    if not number.is_finite() or number < 0:
        raise ImportRejected(f"{label} must be a non-negative number")
    if number != number.quantize(Decimal(1).scaleb(-places)):
        raise ImportRejected(f"{label} allows at most {places} decimal places")
    return format(number.normalize(), "f")


def read_inputs(edited: Path, base: WorkbookData) -> CommercialInputs:
    """Compare an edited workbook with a fresh build of the base version."""
    with tempfile.TemporaryDirectory() as folder:
        pristine = Path(folder) / "base.xlsx"
        build_workbook(base, pristine)
        expected = _cells(pristine)
    actual = _cells(edited)

    for key, label in (("B1", "engagement"), ("B2", "version"), ("B3", "content hash"), ("B4", "input files")):
        if actual.get(("Meta", key)) != expected[("Meta", key)]:
            raise ImportRejected(f"stale or foreign workbook: {label} does not match the current estimate")

    settings = {("Inputs", f"B{row + 1}"): name for name, row in SETTING_ROWS.items()}
    first_rate = RATE_HEADER_ROW + 2
    rate_cells = {("Inputs", f"{col}{first_rate + n}") for n in range(len(base.commercial.rates)) for col in "BC"}
    editable = set(settings) | rate_cells

    changed = sorted(
        f"{sheet}!{cell}"
        for sheet, cell in expected.keys() | actual.keys()
        if (sheet, cell) not in editable and expected.get((sheet, cell)) != actual.get((sheet, cell))
    )
    if changed:
        raise ImportRejected(f"{len(changed)} protected cell(s) changed: {', '.join(changed[:8])}")

    values = {name: _decimal(actual.get(cell), 4, name) for cell, name in settings.items()}
    rates = []
    for offset, rate in enumerate(base.commercial.rates):
        row = first_rate + offset
        rates.append(
            RoleRate(
                role=rate.role,
                cost=_decimal(actual.get(("Inputs", f"B{row}")), 2, f"{rate.role} cost"),
                bill=_decimal(actual.get(("Inputs", f"C{row}")), 2, f"{rate.role} bill"),
            )
        )
    try:
        return CommercialInputs(
            currency=base.commercial.currency,
            provisional=base.commercial.provisional,
            source=base.commercial.source,
            rates=tuple(rates),
            **values,
        )
    except ValidationError as error:
        raise ImportRejected(f"invalid input values: {error}") from error
