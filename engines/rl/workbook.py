"""Resource loading (RL) workbook in the supplied template layout.

Effort only: no rates, prices or margins. Staffing comes from the stored estimate, so the RL and the estimate
workbook cannot disagree. Formulas carry no cached values; a real recalculation is needed to read them.
"""

import math
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import xlsxwriter
from xlsxwriter.utility import xl_col_to_name

from engines.excel import WorkbookData
from engines.staffing import block
from engines.validation.registry import Assumptions, RlProfile

FIRST_WEEK_COL = 5  # column F, as in the template
TEXT_WIDTH = 20  # columns A to T are merged for text blocks, as in the template
LOCATION = {"onshore": "Onsite", "offshore": "Offshore"}
NAVY, PALE = "#17365D", "#E9F0F7"


@dataclass(frozen=True)
class RlInputs:
    data: WorkbookData
    assumptions: Assumptions
    profile: RlProfile
    profile_sha256: str


class RlError(ValueError):
    pass


def _paragraph_height(text: str, characters_per_line: int = 150) -> float:
    return 12.5 * max(1, math.ceil(len(text) / characters_per_line))


def _worked_weeks(data: WorkbookData) -> dict[str, set[int]]:
    weeks: dict[str, set[int]] = {}
    for row in data.schedule.positions:
        for (task, week), _ in row.work.items():
            weeks.setdefault(task, set()).add(week)
    return weeks


def scope_sections(inputs: RlInputs) -> dict[str, list]:
    """Everything the Scope & Assumptions sheet says is derived from the data; nothing is invented."""
    data, a, profile = inputs.data, inputs.assumptions, inputs.profile
    cal, policy = a.calendar, a.policy
    count = len(data.problem.weeks)
    phase_names = {p.id: p.name for p in profile.phases}

    quantities: dict[str, int] = {}
    benchmarks = {b.id: b for b in a.benchmarks}
    for task in data.work.tasks:
        unit = benchmarks[task.spec.benchmark].unit
        if unit != "package":
            quantities[unit] = max(quantities.get(unit, 0), task.spec.quantity)
    names = {"vm": "Virtual machines", "application": "Applications", "database": "Databases"}
    volumetrics = [
        (names[u], f"{q:,}. Provisional planning quantity, not validated by any inventory.")
        for u, q in sorted(quantities.items())
    ]
    unit_names = {"vm": "VMs", "application": "applications", "database": "databases"}
    limits = ", ".join(f"{v:,} {unit_names[k]}" for k, v in a.weekly_concurrency_limits.items())
    volumetrics.append(
        ("Planning window", f"{count} weeks from {cal.mobilisation_date:%d %b %Y} to {cal.target_end_date:%d %b %Y}.")
    )
    volumetrics.append(("Weekly migration limits", f"Up to {limits} per week."))

    in_scope = []
    grouped: dict[str, list[str]] = {}
    for task in data.work.tasks:
        grouped.setdefault(task.spec.phase, []).append(
            f"{task.spec.description} (deliverable: {task.spec.deliverable})"
        )
    for phase in profile.phases:
        if phase.id in grouped:
            in_scope.append((phase.name, "; ".join(grouped[phase.id]) + "."))

    out_of_scope = [("Excluded", text) for text in a.excluded]
    out_of_scope.append(
        (
            "Not yet defined",
            "Customer responsibilities, security and data handling, third-party "
            "dependencies, and approval and change control are not defined for the synthetic demo. "
            "The owner completes them.",
        )
    )

    holidays = ", ".join(f"{d:%d %b %Y}" for d in cal.public_holidays)
    freezes = "; ".join(f"{f.start:%d %b} to {f.end:%d %b %Y} ({f.applies_to})" for f in cal.change_freezes)
    mix = ", ".join(f"{c.level} {_percent(c.demo_share)} at factor {c.factor}" for c in a.complexity)
    stage = data.schedule.report["stages"][0]
    rows = [
        (
            "Status",
            "Planning condition",
            f"Synthetic demo. Made-up values ({a.id}, confirmed for the demo only by {a.confirmed_by_approval}). "
            "Not a benchmark, quotation or commercial approval.",
            "Do not use the figures.",
        ),
        (
            "Schedule",
            "Schedule assumption",
            f"{count} weeks from {cal.mobilisation_date:%d %b %Y}. Public holidays have zero capacity: {holidays}.",
            "Rerun the estimate; effort and end date can change.",
        ),
        (
            "Productivity",
            "Productivity assumption",
            f"Productive time is {cal.productivity_factor} of {cal.paid_hours_per_day} paid hours per working day "
            "(meetings and other non-task time; leave and holidays are excluded).",
            "Rerun the estimate; weekly capacity changes.",
        ),
        (
            "Staffing rules",
            "Resource assumption",
            "Whole people only: one row and one ID per position, assigned or not, one continuous block per position, "
            "no re-hire under a new ID. Idle committed days stay visible.",
            "Never relaxed without a recorded exception.",
        ),
        (
            "Minimum assignment",
            "Resource assumption",
            f"At least {policy.minimum_assignment_working_days} committed working days per position.",
            "Rerun the estimate.",
        ),
        (
            "Leave and holidays",
            "Commercial policy",
            f"{policy.public_holidays} {policy.approved_leave}",
            "Rerun the estimate.",
        ),
        (
            "Change freeze",
            "Schedule assumption",
            f"Production cutover is not scheduled in: {freezes}." if freezes else "No change freeze.",
            "Rerun the estimate.",
        ),
        (
            "Complexity",
            "Effort assumption",
            f"Migration effort uses a blended complexity mix: {mix}.",
            "Rerun the estimate.",
        ),
        (
            "Availability",
            "Resource assumption",
            "Positions are unnamed candidates. Availability across other engagements is not verified.",
            "Check availability before any commitment.",
        ),
        (
            "Plan quality",
            "Planning condition",
            f"Schedule status: {data.schedule.status}; cost gap {stage['gap']:.1%}. The plan is the best found within "
            "the time limit and is not proven cheapest.",
            "Treat resource numbers as indicative.",
        ),
        (
            "Role labels",
            "Presentation",
            f"Role names, service lines and levels are {profile.status}, made-up labels. They do not affect effort.",
            "Confirm or replace before external use.",
        ),
    ]
    for task in data.work.tasks:
        sentences = []
        if task.spec.depends_on:
            sentences.append("starts after " + ", ".join(task.spec.depends_on) + " are complete")
        if task.spec.finish_after:
            sentences.append("does not finish before " + ", ".join(task.spec.finish_after))
        if sentences:
            rows.append(
                (
                    f"{task.spec.id} {phase_names.get(task.spec.phase, task.spec.phase)}",
                    "Dependency",
                    f"{task.spec.description}: " + "; ".join(sentences) + ".",
                    "Rerun the estimate.",
                )
            )
    commercial = [
        (
            "C01",
            "Pricing ownership",
            "Commercial term",
            "This RL is effort only. Rates, contingency, price and margin are in the internal estimate workbook "
            "and need separate commercial approval.",
            "n/a",
        )
    ]
    return {
        "volumetrics": volumetrics,
        "in_scope": in_scope,
        "out_of_scope": out_of_scope,
        "assumptions": rows,
        "commercial": commercial,
    }


def _percent(value: str) -> str:
    return f"{float(value):.0%}"


def build_rl(inputs: RlInputs, path: Path) -> dict:
    """Write the workbook. Returns the row positions that the verifier needs."""
    data, a, profile = inputs.data, inputs.assumptions, inputs.profile
    problem = data.problem
    count = len(problem.weeks)
    last_col = FIRST_WEEK_COL + count - 1
    total_col, util_col = last_col + 1, last_col + 2
    L = xl_col_to_name
    first_letter, last_letter, total_letter = L(FIRST_WEEK_COL), L(last_col), L(total_col)
    full_week_units = max(w.capacity_units for w in problem.weeks)

    locations = {r.role: LOCATION[r.location] for r in a.day_rates}
    positions = {p.position.position_id: p for p in problem.positions}
    used = [s for s in data.schedule.positions if any(s.weeks)]
    order = {role: n for n, role in enumerate(profile.roles)}
    for row in used:
        role = positions[row.position_id].position.role
        if role not in profile.roles:
            raise RlError(f"no RL profile for role {role}")
        if role not in locations:
            raise RlError(f"no location for role {role}")
    used.sort(key=lambda s: (order[positions[s.position_id].position.role], s.position_id))
    program_end = max(block(s.weeks)[1] for s in used)

    book = xlsxwriter.Workbook(str(path), {"strings_to_formulas": False, "strings_to_urls": False})
    book.set_properties(
        {"title": f"Resource loading {data.engagement_id} v{data.version}", "created": datetime(2027, 1, 1)}
    )
    cache: dict[tuple, object] = {}

    def fmt(**kw):
        key = tuple(sorted(kw.items()))
        if key not in cache:
            cache[key] = book.add_format({"font_name": "Calibri", "font_size": 9, "valign": "vcenter", **kw})
        return cache[key]

    rl = book.add_worksheet("RL")
    scope = book.add_worksheet("Scope & Assumptions")
    checks = book.add_worksheet("Checks")
    meta = book.add_worksheet("Meta")

    grey = fmt(bold=True, bg_color="#A6A6A6", align="center", border=1, text_wrap=True)
    # Row 1: four-week period labels. Row 2: headings. Row 3: week commencing.
    for period in range(math.ceil(count / 4)):
        first = FIRST_WEEK_COL + period * 4
        last = min(first + 3, last_col)
        label = f"M{period + 1}"
        if last > first:
            rl.merge_range(0, first, 0, last, label, fmt(bold=True, align="center"))
        else:
            rl.write(0, first, label, fmt(bold=True, align="center"))
    rl.set_row(1, 34)
    for col, label in enumerate(["Phases", "Core Activities", "Ref", "Level", "Onsite / Offshore"]):
        rl.write(1, col, label, grey)
    for week in problem.weeks:
        rl.write(1, FIRST_WEEK_COL + week.index, f"Wk{week.index + 1}", grey)
        rl.write(
            2,
            FIRST_WEEK_COL + week.index,
            f"{week.monday:%d %b}",
            fmt(font_size=6, align="center", rotation=90, font_color="#595959"),
        )
    rl.set_row(2, 28)

    # Activities.
    worked = _worked_weeks(data)
    phase_style = {p.id: p for p in profile.phases}
    row = 3
    pm_role = "project-manager" if "project-manager" in profile.roles else next(iter(profile.roles))
    pm = profile.roles[pm_role]
    activity_rows: list[int] = []

    def gantt(r: int, first: int, last: int, label: str, phase_id: str) -> None:
        phase = phase_style[phase_id]
        style = fmt(bg_color=phase.colour, align="center", font_color="#FFFFFF" if phase.light_text else "#000000")
        if last > first:
            rl.merge_range(r, FIRST_WEEK_COL + first, r, FIRST_WEEK_COL + last, label, style)
        else:
            rl.write(r, FIRST_WEEK_COL + first, label, style)

    def activity(r: int, phase_id: str, ref: str, text: str, level: str, place: str) -> None:
        rl.set_row(r, 24)
        rl.write(
            r,
            1,
            text,
            fmt(
                bg_color=phase_style[phase_id].colour if phase_id == "governance" else "#FFFFFF",
                text_wrap=True,
                border=hair,
            ),
        )
        rl.write(r, 2, ref, fmt(align="center", border=hair))
        rl.write(r, 3, level, fmt(align="center", border=hair))
        rl.write(r, 4, place, fmt(align="center", border=hair))
        activity_rows.append(r)

    hair = 7  # hairline border, close to the template's light grid
    activity(row, "governance", "GOV", profile.governance_label, pm.level, locations.get(pm_role, "Offshore"))
    gantt(row, 0, program_end, "Throughout", "governance")
    rl.write(
        row,
        0,
        phase_style["governance"].name,
        fmt(bold=True, bg_color=phase_style["governance"].colour, align="center", text_wrap=True, border=1),
    )
    row += 1
    tasks_by_phase: dict[str, list] = {}
    for task in data.work.tasks:
        if task.spec.phase not in phase_style:
            raise RlError(f"no RL phase {task.spec.phase}")
        tasks_by_phase.setdefault(task.spec.phase, []).append(task.spec)
    for phase in profile.phases:
        specs = tasks_by_phase.get(phase.id, [])
        if not specs:
            continue
        top = row
        for spec in specs:
            role = profile.roles[spec.role]
            activity(row, phase.id, spec.id, spec.description, role.level, locations[spec.role])
            weeks = sorted(worked.get(spec.id, ()))
            if weeks:
                gantt(row, weeks[0], weeks[-1], profile.labels.get(spec.id, spec.description[:14]), phase.id)
            row += 1
        style = fmt(
            bold=True,
            bg_color=phase.colour,
            align="center",
            text_wrap=True,
            border=1,
            font_color="#FFFFFF" if phase.light_text else "#000000",
        )
        if row - 1 > top:
            rl.merge_range(top, 0, row - 1, 0, phase.name, style)
        else:
            rl.write(top, 0, phase.name, style)
    activity_end = row - 1

    # Resources.
    row += 1
    for col, label in enumerate(["Position ID", "Resource (Staff and Skill)", "SL", "Level", "Location"]):
        rl.write(row, col, label, fmt(bold=True, align="center", bottom=1))
    for week in problem.weeks:
        rl.write(row, FIRST_WEEK_COL + week.index, f"W{week.index + 1}", fmt(bold=True, align="center", bottom=1))
    rl.write(row, total_col, "Weeks", fmt(bold=True, align="center", bottom=1))
    first_resource = row + 1
    for item in used:
        row += 1
        pos = positions[item.position_id].position
        role = profile.roles[pos.role]
        rl.write(row, 0, pos.position_id, fmt())
        rl.write(row, 1, role.label, fmt())
        rl.write(row, 2, role.service_line, fmt(align="center"))
        rl.write(row, 3, role.level, fmt(align="center"))
        rl.write(row, 4, locations[pos.role], fmt(align="center"))
        for week, on in enumerate(item.weeks):
            if on:
                rl.write_number(row, FIRST_WEEK_COL + week, 1, fmt(align="center", bg_color="#DDEBF7"))
        rl.write_formula(row, total_col, f"=SUM({first_letter}{row + 1}:{last_letter}{row + 1})", fmt(align="center"))
    last_resource = row
    r1, rn = first_resource + 1, last_resource + 1  # one-based
    rl.data_validation(first_resource, 2, last_resource, 2, {"validate": "list", "source": list(profile.service_lines)})
    rl.data_validation(first_resource, 3, last_resource, 3, {"validate": "list", "source": ["SM", "M", "SA", "A"]})
    rl.data_validation(first_resource, 4, last_resource, 4, {"validate": "list", "source": ["Onsite", "Offshore"]})

    row += 1
    total_row = row
    rl.merge_range(row, 0, row, 4, "Total (FTE)", fmt(bold=True, align="right"))
    for week in range(count):
        letter = L(FIRST_WEEK_COL + week)
        rl.write_formula(
            row,
            FIRST_WEEK_COL + week,
            f"=SUM({letter}{r1}:{letter}{rn})",
            fmt(bold=True, bg_color="#FFE699", align="center"),
        )
    rl.write_formula(
        row,
        total_col,
        f"=SUM({first_letter}{row + 1}:{last_letter}{row + 1})",
        fmt(bold=True, bg_color="#FFE699", align="center"),
    )
    row += 1
    month_row = row
    rl.merge_range(row, 0, row, 4, "Man-Months (4-week periods)", fmt(bold=True, align="right"))
    peak_row = row + 1
    rl.merge_range(peak_row, 0, peak_row, 4, "Peak FTE (per period)", fmt(bold=True, align="right"))
    for period in range(math.ceil(count / 4)):
        first = FIRST_WEEK_COL + period * 4
        last = min(first + 3, last_col)
        span = f"{L(first)}{total_row + 1}:{L(last)}{total_row + 1}"
        for target, formula, number in ((month_row, f"=SUM({span})/4", "0.0"), (peak_row, f"=MAX({span})", "0")):
            style = fmt(bold=True, align="center", num_format=number)
            if last > first:
                rl.merge_range(target, first, target, last, "", style)
            rl.write_formula(target, first, formula, style)
    row = peak_row + 2

    # Summary measures.
    person_weeks_row = row
    rows_range = f"{first_letter}{r1}:{last_letter}{rn}"
    entries = [
        ("Total person-weeks", f"=SUM({rows_range})", "0"),
        (
            "Onsite share (calculated)",
            f'=IF(B{row + 1}=0,0,SUMPRODUCT(($E${r1}:$E${rn}="Onsite")*{rows_range})/B{row + 1})',
            "0.0%",
        ),
        (
            "Offshore share (calculated)",
            f'=IF(B{row + 1}=0,0,SUMPRODUCT(($E${r1}:$E${rn}="Offshore")*{rows_range})/B{row + 1})',
            "0.0%",
        ),
        ("Onsite : Offshore (calculated)", f'=TEXT(B{row + 2},"0%")&" : "&TEXT(B{row + 3},"0%")', "@"),
    ]
    for label, formula, number in entries:
        rl.write(row, 0, label, fmt(bold=True))
        rl.write_formula(row, 1, formula, fmt(align="left", num_format=number))
        row += 1
    rl.write(row, 0, "AI efficiency considered", fmt(bold=True))
    rl.write(row, 1, "Not deducted. No AI efficiency is applied to this estimate.", fmt())
    row += 2
    on_row, off_row = person_weeks_row + 1, person_weeks_row + 2

    def section(title: str) -> None:
        nonlocal row
        rl.merge_range(
            row, 0, row, TEXT_WIDTH - 1, title, fmt(bold=True, font_size=10, bg_color=NAVY, font_color="#FFFFFF")
        )
        row += 1

    def paragraph(label: str, text: str) -> None:
        nonlocal row
        rl.write(row, 0, label, fmt(bold=True, bg_color=PALE, text_wrap=True, valign="top"))
        rl.merge_range(row, 1, row, TEXT_WIDTH - 1, text, fmt(text_wrap=True, valign="top"))
        rl.set_row(row, _paragraph_height(text))
        row += 1

    sections = scope_sections(inputs)
    section("VOLUMETRICS - PROVISIONAL BASELINE")
    for label, text in sections["volumetrics"]:
        paragraph(label, text)
    row += 1
    section("IN SCOPE - PROPOSED DELIVERY")
    for label, text in sections["in_scope"]:
        paragraph(label, text)
    row += 1
    section("OUT OF SCOPE AND DELIVERY BOUNDARIES")
    for label, text in sections["out_of_scope"]:
        paragraph(label, text)
    row += 1
    paragraph("Detail", "Numbered assumptions and dependencies are on the Scope & Assumptions sheet.")
    row += 2

    # Utilisation check.
    section("UTILISATION CHECK - ALLOCATED TIME AND PRODUCTIVE EFFORT")
    stage = data.schedule.report["stages"][0]
    paragraph(
        "Status",
        f"Synthetic demo, internal only. Schedule {data.schedule.status} "
        f"(cost gap {stage['gap']:.1%}). Effort only; no rates or prices.",
    )
    paragraph(
        "Productive effort",
        "Each cell is the work assigned to a person in a week divided by a full working "
        "week of productive hours. A holiday week therefore tops out below 1. Blue cells above are allocated "
        "time; this block shows how much of it is planned work.",
    )
    paragraph(
        "Duration",
        f"{count} weeks from {a.calendar.mobilisation_date:%d %b %Y}; the last position ends in "
        f"week {program_end + 1}.",
    )
    cap_row = row
    rl.write(row, 0, "Capacity per allocated week (input)", fmt(bold=True))
    rl.write_number(row, 1, 1, fmt(bg_color="#FFF2CC", border=1, align="left"))
    row += 2
    for col, label in enumerate(["Position ID", "Productive effort (planned work)", "SL", "Level", "Location"]):
        rl.write(row, col, label, fmt(bold=True, align="center", bottom=1))
    for week in problem.weeks:
        rl.write(row, FIRST_WEEK_COL + week.index, f"W{week.index + 1}", fmt(bold=True, align="center", bottom=1))
    rl.write(row, total_col, "Weeks", fmt(bold=True, align="center", bottom=1))
    rl.write(row, util_col, "Utilisation", fmt(bold=True, align="center", bottom=1))
    first_prod = row + 1
    for index, item in enumerate(used):
        row += 1
        pos = positions[item.position_id].position
        role = profile.roles[pos.role]
        rl.write(row, 0, pos.position_id, fmt())
        rl.write(row, 1, role.label, fmt())
        rl.write(row, 2, role.service_line, fmt(align="center"))
        rl.write(row, 3, role.level, fmt(align="center"))
        rl.write(row, 4, locations[pos.role], fmt(align="center"))
        per_week: dict[int, int] = {}
        for (_, week), units in item.work.items():
            per_week[week] = per_week.get(week, 0) + units
        for week, units in per_week.items():
            rl.write_number(
                row,
                FIRST_WEEK_COL + week,
                units / full_week_units,
                fmt(align="center", num_format="0.00", bg_color="#DDEBF7"),
            )
        rl.write_formula(
            row,
            total_col,
            f"=SUM({first_letter}{row + 1}:{last_letter}{row + 1})",
            fmt(align="center", num_format="0.00"),
        )
        alloc = f"${total_letter}{first_resource + index + 1}"
        rl.write_formula(
            row,
            util_col,
            f'=IFERROR({total_letter}{row + 1}/({alloc}*$B${cap_row + 1}),"")',
            fmt(align="center", num_format="0%"),
        )
    last_prod = row
    p1, pn = first_prod + 1, last_prod + 1
    row += 1
    prod_total = row
    rl.merge_range(row, 0, row, 4, "Total productive FTE", fmt(bold=True, align="right"))
    for week in range(count):
        letter = L(FIRST_WEEK_COL + week)
        rl.write_formula(
            row,
            FIRST_WEEK_COL + week,
            f"=SUM({letter}{p1}:{letter}{pn})",
            fmt(bold=True, bg_color="#FFE699", align="center", num_format="0.0"),
        )
    row += 1
    rl.merge_range(row, 0, row, 4, "Weekly utilisation (productive / allocated)", fmt(bold=True, align="right"))
    for week in range(count):
        letter = L(FIRST_WEEK_COL + week)
        allocated = f"{letter}{total_row + 1}"
        rl.write_formula(
            row,
            FIRST_WEEK_COL + week,
            f'=IF({allocated}=0,"",{letter}{prod_total + 1}/({allocated}*$B${cap_row + 1}))',
            fmt(align="center", num_format="0%", font_size=8),
        )
    row += 2
    prod_range = f"{first_letter}{p1}:{last_letter}{pn}"
    prod_person_weeks = row
    measures = [
        ("Total productive person-weeks", f"=SUM({prod_range})", "0.0"),
        ("Project utilisation", f"=IFERROR(B{row + 1}/(B{person_weeks_row + 1}*$B${cap_row + 1}),0)", "0.0%"),
        ("Busiest person-week (planned)", f"=MAX({prod_range})", "0.00"),
        ("Lowest person utilisation", f"=MIN({L(util_col)}{p1}:{L(util_col)}{pn})", "0%"),
    ]
    for label, formula, number in measures:
        rl.write(row, 0, label, fmt(bold=True))
        rl.write_formula(row, 1, formula, fmt(align="left", num_format=number))
        row += 1
    paragraph(
        "Reading",
        "Retained oversight positions are committed for the whole programme, so their unused "
        "time is shown and costed rather than hidden. Whole-person staffing means allocated time can exceed "
        "planned work.",
    )

    rl.set_column(0, 0, 24)
    rl.set_column(1, 1, 44)
    rl.set_column(2, 3, 7)
    rl.set_column(4, 4, 10)
    rl.set_column(FIRST_WEEK_COL, last_col, 4.3)
    rl.set_column(total_col, util_col, 9)
    rl.freeze_panes(3, 2)
    rl.set_landscape()
    rl.fit_to_pages(1, 0)

    # Scope & Assumptions.
    scope.set_column(0, 0, 28)
    scope.set_column(1, 2, 22)
    scope.set_column(3, 3, 60)
    scope.set_column(4, 4, 34)
    scope.merge_range(
        0,
        0,
        0,
        4,
        "SYNTHETIC DEMO | SCOPE, ASSUMPTIONS & APPROVAL",
        fmt(bold=True, font_size=12, bg_color=NAVY, font_color="#FFFFFF"),
    )
    scope.merge_range(
        1,
        0,
        1,
        4,
        "Draft, internal only. Synthetic data and made-up values. Effort only. Nothing "
        "here is an approval: no human review or commercial approval has been recorded.",
        fmt(italic=True, text_wrap=True),
    )
    scope.set_row(1, 26)
    r = 3
    for title, key in (
        ("VOLUMETRICS - PROVISIONAL", "volumetrics"),
        ("IN SCOPE", "in_scope"),
        ("OUT OF SCOPE AND CUSTOMER RESPONSIBILITIES", "out_of_scope"),
    ):
        scope.merge_range(r, 0, r, 4, title, fmt(bold=True, font_size=10, bg_color=NAVY, font_color="#FFFFFF"))
        r += 1
        for label, text in sections[key]:
            scope.write(r, 0, label, fmt(bold=True, bg_color=PALE, text_wrap=True, valign="top"))
            scope.merge_range(r, 1, r, 4, text, fmt(text_wrap=True, valign="top"))
            scope.set_row(r, _paragraph_height(text, 110))
            r += 1
        r += 1
    scope.merge_range(
        r,
        0,
        r,
        4,
        "ASSUMPTIONS & DELIVERY DEPENDENCIES",
        fmt(bold=True, font_size=10, bg_color=NAVY, font_color="#FFFFFF"),
    )
    r += 1
    for col, label in enumerate(["ID", "Category", "Type", "Assumption / dependency", "If not true / consequence"]):
        scope.write(r, col, label, grey)
    r += 1
    for number, (category, kind, text, consequence) in enumerate(sections["assumptions"], start=1):
        scope.write(r, 0, f"A{number:02d}", fmt(valign="top"))
        for col, value in enumerate((category, kind, text, consequence), start=1):
            scope.write(r, col, value, fmt(text_wrap=True, valign="top"))
        scope.set_row(r, _paragraph_height(text, 70))
        r += 1
    for ident, category, kind, text, consequence in sections["commercial"]:
        scope.write(r, 0, ident, fmt(valign="top"))
        for col, value in enumerate((category, kind, text, consequence), start=1):
            scope.write(r, col, value, fmt(text_wrap=True, valign="top"))
        scope.set_row(r, _paragraph_height(text, 70))
        r += 1
    scope.freeze_panes(3, 0)
    scope.set_landscape()
    scope.fit_to_pages(1, 0)

    # Checks: engine values against workbook formulas.
    summary = data.summary
    committed_weeks = sum(sum(s.weeks) for s in used)
    expected = [
        ("Positions on the RL", summary.unique_positions, f"=COUNTA(RL!A{r1}:A{rn})"),
        ("Person-weeks", committed_weeks, f"=RL!B{person_weeks_row + 1}"),
        ("Weekly headcount adds to person-weeks", committed_weeks, f"=RL!{total_letter}{total_row + 1}"),
        (
            "Peak weekly FTE",
            summary.peak_headcount,
            f"=MAX(RL!{first_letter}{total_row + 1}:{last_letter}{total_row + 1})",
        ),
        ("Assigned hours", float(summary.assigned_hours), f"=RL!B{prod_person_weeks + 1}*{full_week_units / 10}"),
        ("Activities on the RL", len(data.work.tasks) + 1, f"=COUNTA(RL!C{activity_rows[0] + 1}:C{activity_end + 1})"),
        ("Onsite and offshore shares add to 1", 1, f"=RL!B{on_row + 1}+RL!B{off_row + 1}"),
    ]
    checks.set_column(0, 0, 40)
    checks.set_column(1, 3, 18)
    for col, label in enumerate(["Check", "Engine", "RL formula", "Result"]):
        checks.write(0, col, label, grey)
    for index, (label, want, formula) in enumerate(expected, start=1):
        checks.write(index, 0, label, fmt())
        checks.write_number(index, 1, float(want), fmt(num_format="#,##0.0"))
        checks.write_formula(index, 2, formula, fmt(num_format="#,##0.0"))
        checks.write_formula(index, 3, f'=IF(ABS(B{index + 1}-C{index + 1})<0.005,"PASS","FAIL")', fmt(bold=True))
    end = len(expected) + 1
    checks.write(end + 1, 0, "Overall", fmt(bold=True))
    checks.write_formula(end + 1, 3, f'=IF(COUNTIF(D2:D{end + 1},"FAIL")=0,"PASS","FAIL")', fmt(bold=True))

    meta.set_column(0, 0, 28)
    meta.set_column(1, 1, 80)
    for index, (key, value) in enumerate(
        [
            ("Engagement", data.engagement_id),
            ("Canonical version", data.version),
            ("Canonical content SHA-256", data.content_sha256),
            ("Input files SHA-256", data.inputs_sha256),
            ("RL profile SHA-256", inputs.profile_sha256),
            ("RL profile status", inputs.profile.status),
            ("Schedule status", data.schedule.status),
            ("Audience", "internal"),
            ("Contents", "Effort only. No rates, prices or margins."),
        ]
    ):
        meta.write(index, 0, key, fmt(bold=True))
        meta.write(index, 1, str(value), fmt())

    book.close()
    return {
        "total_row": total_row + 1,
        "first_resource": r1,
        "last_resource": rn,
        "person_weeks_row": person_weeks_row + 1,
        "weeks": count,
        "checks_rows": len(expected),
    }
