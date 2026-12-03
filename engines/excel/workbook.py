"""Write the internal estimate workbook. Engine results are authoritative; formulas must reconcile.

No cached formula values are written, so a figure can only come from a real recalculation.
"""

from dataclasses import dataclass
from datetime import datetime, time
from decimal import Decimal
from pathlib import Path

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name, xl_rowcol_to_cell

from engines.commercial import CommercialSummary
from engines.estimation import WorkBreakdown
from engines.model import CommercialInputs
from engines.scheduling import Schedule, SchedulingProblem

# Cells the importer may accept. Everything else must be unchanged.
SETTING_ROWS = {"contingency_rate": 2, "target_gross_margin": 3, "minimum_gross_margin": 4}
RATE_HEADER_ROW = 6  # zero-based; rates start on the next row


@dataclass(frozen=True)
class WorkbookData:
    engagement_id: str
    version: int
    content_sha256: str
    inputs_sha256: str  # calendar, benchmark and work breakdown files
    commercial: CommercialInputs
    work: WorkBreakdown
    problem: SchedulingProblem
    schedule: Schedule
    summary: CommercialSummary
    scenarios: tuple[dict, ...] = ()


def build_workbook(data: WorkbookData, path: Path) -> None:
    book = xlsxwriter.Workbook(str(path), {"strings_to_formulas": False, "strings_to_urls": False})
    # A fixed timestamp keeps repeated builds of the same version identical.
    book.set_properties({"title": f"Estimate {data.engagement_id} v{data.version}", "created": datetime(2027, 1, 1)})
    styles = {
        "title": book.add_format({"bold": True, "font_size": 14}),
        "head": book.add_format(
            {
                "bold": True,
                "bg_color": "#1F4E5A",
                "font_color": "#FFFFFF",
                "border": 1,
                "text_wrap": True,
                "valign": "top",
            }
        ),
        "input": book.add_format({"bg_color": "#FFF2CC", "border": 1, "locked": False, "num_format": "#,##0.00"}),
        "ratio_input": book.add_format({"bg_color": "#FFF2CC", "border": 1, "locked": False, "num_format": "0.00%"}),
        "money": book.add_format({"num_format": "#,##0.00"}),
        "number": book.add_format({"num_format": "#,##0.0"}),
        "pct": book.add_format({"num_format": "0.0%"}),
        "date": book.add_format({"num_format": "dd-mmm-yy"}),
        "on": book.add_format({"bg_color": "#2E8B8B", "font_color": "#FFFFFF"}),
        "bad": book.add_format({"bg_color": "#F4B6B0"}),
        "note": book.add_format({"italic": True, "text_wrap": True, "valign": "top"}),
    }
    names = ["ReadMe", "Summary", "Inputs", "WBS", "Loading", "Weekly", "Pricing", "Scenarios", "Validation", "Meta"]
    sheets = {name: book.add_worksheet(name) for name in names}

    def header(sheet, row, labels, col=0):
        sheet.write_row(row, col, labels, styles["head"])

    # ReadMe
    sheet = sheets["ReadMe"]
    sheet.set_column(0, 0, 110)
    sheet.write(0, 0, f"Internal estimate: {data.engagement_id}, version {data.version}", styles["title"])
    notes = [
        "SYNTHETIC DEMONSTRATION. Made-up quantities, rates and benchmarks. Not a quotation or commitment.",
        "INTERNAL: contains cost rates and margins. Do not send to a customer.",
        "Not commercially approved.",
        "Yellow cells on Inputs are the only cells that can be imported. Any other change is rejected.",
        "Import: python -m engines.pipeline import synthetic-demo <file>. This creates a new version.",
        "Changing rates changes costs here at once; the schedule is only re-optimised by a new estimate run.",
        "Loading shows one row per candidate position. 1 means committed for the whole week.",
        "Monthly figures assign each week to the month of its Monday.",
        "Excluded: Azure consumption, travel, licences, suppliers, taxes, cash flow and revenue recognition.",
    ]
    for row, note in enumerate(notes, start=2):
        sheet.write(row, 0, note, styles["note"])

    # Inputs
    sheet = sheets["Inputs"]
    sheet.set_column(0, 0, 28)
    sheet.set_column(1, 3, 16)
    sheet.write(0, 0, f"Commercial inputs ({data.commercial.currency})", styles["title"])
    for key, row in SETTING_ROWS.items():
        sheet.write(row, 0, key.replace("_", " ").capitalize())
        sheet.write_number(row, 1, float(Decimal(getattr(data.commercial, key))), styles["ratio_input"])
    header(sheet, RATE_HEADER_ROW, ["Role", "Cost per day", "Bill per day"])
    for offset, rate in enumerate(data.commercial.rates, start=1):
        row = RATE_HEADER_ROW + offset
        sheet.write(row, 0, rate.role)
        sheet.write_number(row, 1, float(Decimal(rate.cost)), styles["input"])
        sheet.write_number(row, 2, float(Decimal(rate.bill)), styles["input"])
        sheet.data_validation(row, 1, row, 2, {"validate": "decimal", "criteria": ">=", "value": 0})
    sheet.data_validation(2, 1, 4, 1, {"validate": "decimal", "criteria": "between", "minimum": 0, "maximum": 0.99})
    rate_end = RATE_HEADER_ROW + len(data.commercial.rates) + 1
    rate_range = f"Inputs!$A${RATE_HEADER_ROW + 2}:$C${rate_end}"

    # WBS
    sheet = sheets["WBS"]
    header(
        sheet,
        0,
        [
            "WBS",
            "Project code",
            "Tower",
            "Phase",
            "Description",
            "Role",
            "Quantity",
            "Hours per unit",
            "Productive hours",
            "Depends on",
            "Max people",
            "Deliverable",
            "Acceptance",
            "Finishes after",
        ],
    )
    for row, task in enumerate(data.work.tasks, start=1):
        s = task.spec
        per_unit = task.hours / s.quantity if s.quantity else Decimal(0)
        sheet.write_row(row, 0, [s.id, s.project_code, s.tower, s.phase, s.description, s.role])
        sheet.write_number(row, 6, s.quantity)
        sheet.write_number(row, 7, float(per_unit))
        sheet.write_formula(row, 8, f"=G{row + 1}*H{row + 1}", styles["number"])
        sheet.write_row(
            row, 9, [", ".join(s.depends_on), s.max_people, s.deliverable, s.acceptance, ", ".join(s.finish_after)]
        )
    total_row = len(data.work.tasks) + 1
    sheet.write(total_row, 7, "Total")
    sheet.write_formula(total_row, 8, f"=SUM(I2:I{total_row})", styles["number"])
    sheet.set_column(0, 3, 14)
    sheet.set_column(4, 5, 34)
    sheet.set_column(6, 10, 14)
    sheet.set_column(11, 12, 36)
    sheet.set_column(13, 13, 24)
    sheet.freeze_panes(1, 1)
    sheet.autofilter(0, 0, total_row - 1, 13)

    # Loading: fixed columns, then one column per week.
    sheet = sheets["Loading"]
    weeks = data.problem.weeks
    fixed = [
        "Position",
        "Role",
        "Tower",
        "Status",
        "Mobilise",
        "Demobilise",
        "Committed days",
        "Paid hours",
        "Productive hours",
        "Assigned hours",
        "Unused hours",
        "Utilisation",
        "Cost per day",
        "Cost",
        "Billing (T&M)",
    ]
    first_week_col = len(fixed)
    last_col = first_week_col + len(weeks) - 1
    first, last = xl_col_to_name(first_week_col), xl_col_to_name(last_col)
    sheet.write(0, first_week_col - 1, "Week start")
    sheet.write(1, first_week_col - 1, "Working days")
    sheet.write(2, first_week_col - 1, "Productive hours")
    for week in weeks:
        col = first_week_col + week.index
        sheet.write_datetime(0, col, datetime.combine(week.monday, time()), styles["date"])
        sheet.write_number(1, col, week.committed_days)
        sheet.write_number(2, col, week.capacity_units / 10)
    header(sheet, 3, fixed + [f"W{w.index + 1}" for w in weeks])
    planned = {p.position.position_id: p.position for p in data.problem.positions}
    top = 4
    for row, item in enumerate(data.schedule.positions, start=top):
        n = row + 1
        position = planned[item.position_id]
        span = f"{first}{n}:{last}{n}"
        sheet.write_row(row, 0, [position.position_id, position.role, position.tower])
        # _xlfn. marks XMATCH as a newer function in the file format.
        sheet.write_formula(
            row,
            3,
            (
                f'=IF(COUNT({span})<>COLUMNS({span}),"INVALID",'
                f'IF(COUNTIF({span},0)+COUNTIF({span},1)<>COLUMNS({span}),"INVALID",'
                f'IF(COUNTIF({span},1)=0,"UNASSIGNED",'
                f'IF(_xlfn.XMATCH(1,{span},0,-1)-_xlfn.XMATCH(1,{span},0,1)+1=COUNTIF({span},1),"VALID","INVALID"))))'
            ),
        )
        dates = f"${first}$1:${last}$1"
        sheet.write_formula(row, 4, f'=IF(D{n}="VALID",INDEX({dates},_xlfn.XMATCH(1,{span},0,1)),"")', styles["date"])
        sheet.write_formula(
            row, 5, f'=IF(D{n}="VALID",INDEX({dates},_xlfn.XMATCH(1,{span},0,-1))+4,"")', styles["date"]
        )
        sheet.write_formula(row, 6, f"=SUMPRODUCT({span},${first}$2:${last}$2)")
        sheet.write_formula(row, 7, f"=G{n}*{data.problem.paid_hours_per_day}", styles["number"])
        sheet.write_formula(row, 8, f"=SUMPRODUCT({span},${first}$3:${last}$3)", styles["number"])
        sheet.write_number(row, 9, sum(item.work.values()) / 10, styles["number"])
        sheet.write_formula(row, 10, f"=I{n}-J{n}", styles["number"])
        sheet.write_formula(row, 11, f'=IF(I{n}=0,"",J{n}/I{n})', styles["pct"])
        sheet.write_formula(row, 12, f"=VLOOKUP(B{n},{rate_range},2,FALSE)", styles["money"])
        sheet.write_formula(row, 13, f"=ROUND(G{n}*M{n},2)", styles["money"])
        sheet.write_formula(row, 14, f"=ROUND(G{n}*VLOOKUP(B{n},{rate_range},3,FALSE),2)", styles["money"])
        for week, value in enumerate(item.weeks):
            sheet.write_number(row, first_week_col + week, value)
    end = top + len(data.schedule.positions)  # last data row, one-based
    grid = f"{first}{top + 1}:{last}{end}"
    sheet.conditional_format(grid, {"type": "cell", "criteria": "==", "value": 1, "format": styles["on"]})
    sheet.conditional_format(
        f"D{top + 1}:D{end}", {"type": "cell", "criteria": "==", "value": '"INVALID"', "format": styles["bad"]}
    )
    sheet.set_column(0, 0, 16)
    sheet.set_column(1, 2, 24)
    sheet.set_column(3, 14, 14)
    sheet.set_column(first_week_col, last_col, 9)
    sheet.freeze_panes(4, 1)
    sheet.autofilter(3, 0, end - 1, first_week_col - 1)

    # Weekly and monthly
    sheet = sheets["Weekly"]
    header(sheet, 0, ["Week", "Week start", "Headcount", "Committed person-days"])
    for week in weeks:
        row, col = week.index + 1, xl_col_to_name(first_week_col + week.index)
        sheet.write_number(row, 0, week.index + 1)
        sheet.write_formula(row, 1, f"=Loading!{col}1", styles["date"])
        sheet.write_formula(row, 2, f"=SUM(Loading!{col}{top + 1}:{col}{end})")
        sheet.write_formula(row, 3, f"=C{row + 1}*Loading!{col}2")
    n = len(weeks) + 1
    header(sheet, 0, ["Month", "Peak weekly headcount", "Committed person-days", "Unique positions"], col=5)
    months = sorted({(w.monday.year, w.monday.month) for w in weeks})
    for row, (year, month) in enumerate(months, start=1):
        members = [w.index for w in weeks if (w.monday.year, w.monday.month) == (year, month)]
        a, b = min(members) + 2, max(members) + 2
        left, right = xl_col_to_name(first_week_col + members[0]), xl_col_to_name(first_week_col + members[-1])
        sheet.write(row, 5, f"{year}-{month:02d}")
        sheet.write_formula(row, 6, f"=MAX(C{a}:C{b})")
        sheet.write_formula(row, 7, f"=SUM(D{a}:D{b})")
        block_ref = f"Loading!{left}{top + 1}:{right}{end}"
        ones = "{" + ";".join("1" for _ in members) + "}"
        sheet.write_formula(row, 8, f"=SUMPRODUCT(--(MMULT({block_ref},{ones})>0))")
    sheet.set_column(0, 8, 22)
    sheet.freeze_panes(1, 0)

    # Pricing
    sheet = sheets["Pricing"]
    sheet.set_column(0, 0, 42)
    sheet.set_column(1, 1, 20)
    sheet.write(0, 0, f"Pricing ({data.commercial.currency}, internal)", styles["title"])
    rows = [
        ("Delivery cost (committed days)", f"=SUM(Loading!N{top + 1}:N{end})", "money"),
        ("Contingency", "=ROUND(B2*Inputs!B3,2)", "money"),
        ("Total cost", "=B2+B3", "money"),
        ("Fixed price at target margin", "=ROUND(B4/(1-Inputs!B4),2)", "money"),
        ("Margin on fixed price", '=IF(B5=0,"",(B5-B4)/B5)', "pct"),
        ("T&M revenue if every committed day is billed", f"=SUM(Loading!O{top + 1}:O{end})", "money"),
        ("T&M margin", '=IF(B7=0,"",(B7-B4)/B7)', "pct"),
        ("T&M margin against minimum", '=IF(B7=0,"NO REVENUE",IF(B8>=Inputs!B5,"MEETS","BELOW"))', "money"),
    ]
    for row, (label, formula, style) in enumerate(rows, start=1):
        sheet.write(row, 0, label)
        sheet.write_formula(row, 1, formula, styles[style])

    # Summary
    sheet = sheets["Summary"]
    sheet.set_column(0, 0, 36)
    sheet.set_column(1, 1, 22)
    sheet.write(0, 0, "Summary (synthetic, not approved)", styles["title"])
    metrics = [
        ("Positions assigned", f'=COUNTIF(Loading!D{top + 1}:D{end},"VALID")', None),
        ("Peak weekly headcount", f"=MAX(Weekly!C2:C{n})", None),
        ("Committed person-days", f"=SUM(Loading!G{top + 1}:G{end})", None),
        ("Productive hours", f"=SUM(Loading!I{top + 1}:I{end})", "number"),
        ("Assigned hours", f"=SUM(Loading!J{top + 1}:J{end})", "number"),
        ("Unused hours", "=B5-B6", "number"),
        ("Utilisation", '=IF(B5=0,"",B6/B5)', "pct"),
        ("Delivery cost", "=Pricing!B2", "money"),
        ("Total cost with contingency", "=Pricing!B4", "money"),
        ("Fixed price at target margin", "=Pricing!B5", "money"),
        ("T&M margin", "=Pricing!B8", "pct"),
    ]
    for row, (label, formula, style) in enumerate(metrics, start=1):
        sheet.write(row, 0, label)
        sheet.write_formula(row, 1, formula, styles.get(style))
    extra = len(metrics) + 1
    sheet.write(extra, 0, "Idle cost (engine, at generation)")
    sheet.write_number(extra, 1, float(data.summary.idle_cost), styles["money"])
    sheet.write(extra + 1, 0, "Schedule status")
    sheet.write(extra + 1, 1, data.schedule.status)
    for offset, warning in enumerate(data.summary.warnings, start=3):
        sheet.write(extra + offset, 0, f"Warning: {warning}", styles["bad"])
    chart = book.add_chart({"type": "column"})
    chart.add_series({"name": "Headcount", "categories": f"=Weekly!$A$2:$A${n}", "values": f"=Weekly!$C$2:$C${n}"})
    chart.set_title({"name": "Weekly headcount"})
    chart.set_x_axis({"name": "Week"})
    chart.set_y_axis({"name": "Positions", "min": 0})
    chart.set_legend({"none": True})
    chart.set_size({"width": 760, "height": 320})
    sheet.insert_chart("D2", chart)

    # Scenarios: each needs its own scheduling run, so these are engine values rather than formulas.
    sheet = sheets["Scenarios"]
    columns = [
        "scenario",
        "status",
        "gap",
        "positions",
        "peak",
        "committed_days",
        "unused_hours",
        "last_week",
        "total_cost",
        "target_price",
        "tm_margin",
        "note",
    ]
    header(sheet, 0, [c.replace("_", " ").capitalize() for c in columns])
    for row, scenario in enumerate(data.scenarios, start=1):
        for col, key in enumerate(columns):
            value = scenario.get(key)
            if value is not None:
                sheet.write(row, col, value)
    sheet.set_column(0, 10, 18)
    sheet.set_column(11, 11, 120)

    # Validation
    sheet = sheets["Validation"]
    sheet.set_column(0, 0, 52)
    sheet.set_column(1, 3, 20)
    header(sheet, 0, ["Check", "Workbook", "Engine", "Result"])
    checks = [
        ("Invalid staffing rows", f'=COUNTIF(Loading!D{top + 1}:D{end},"INVALID")', 0),
        ("Positions assigned", "=Summary!B2", data.summary.unique_positions),
        ("Peak weekly headcount", "=Summary!B3", data.summary.peak_headcount),
        ("Committed person-days", "=Summary!B4", data.summary.committed_days),
        ("Assigned hours equal WBS hours (tenths)", "=ROUND(Summary!B6,1)", float(data.summary.assigned_hours)),
        ("Delivery cost", "=Pricing!B2", float(data.summary.delivery_cost)),
        ("Total cost", "=Pricing!B4", float(data.summary.total_cost)),
        ("Fixed price", "=Pricing!B5", float(data.summary.target_price)),
        ("T&M revenue", "=Pricing!B7", float(data.summary.tm_revenue)),
    ]
    for row, (label, formula, expected) in enumerate(checks, start=1):
        sheet.write(row, 0, label)
        sheet.write_formula(row, 1, formula, styles["money"])
        sheet.write_number(row, 2, expected, styles["money"])
        a, b = xl_rowcol_to_cell(row, 1), xl_rowcol_to_cell(row, 2)
        sheet.write_formula(row, 3, f'=IF(ROUND({a}-{b},2)=0,"PASS","FAIL")')
    sheet.conditional_format(
        1, 3, len(checks), 3, {"type": "cell", "criteria": "==", "value": '"FAIL"', "format": styles["bad"]}
    )
    sheet.write(
        len(checks) + 2,
        0,
        "Engine columns hold the values at generation. After editing inputs they differ "
        "until the change is imported and re-estimated.",
        styles["note"],
    )

    # Meta
    sheet = sheets["Meta"]
    sheet.set_column(0, 0, 24)
    sheet.set_column(1, 1, 80)
    meta = [
        ("engagement_id", data.engagement_id),
        ("version", data.version),
        ("content_sha256", data.content_sha256),
        ("inputs_sha256", data.inputs_sha256),
        ("classification", "internal"),
        ("schedule_status", data.schedule.status),
        ("solver", data.schedule.report.get("solver", "")),
    ]
    for row, (key, value) in enumerate(meta):
        sheet.write(row, 0, key)
        sheet.write(row, 1, value)

    for sheet in sheets.values():
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
        sheet.protect("", {"autofilter": True, "format_columns": True, "sort": False})
    sheets["Summary"].activate()
    book.close()
