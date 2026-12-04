"""Builders for the five bid pack outputs. Each takes one view (see bidpack_data) and writes one file.

A builder reads only the view it is given. The customer view has no internal fields, so a customer output cannot repeat
one by accident; the internal view adds an `internal` block that customer builders never see.
"""

import re
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

import xlsxwriter
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE

from engines.deck.builder import PHASE_RAMP, Deck, clip
from engines.deck.theme import (
    BLUE,
    CONTENT_W,
    FOOT_DARK,
    HEAD,
    INK,
    LIGHT,
    MARGIN,
    MINT,
    NAVY,
    PANEL,
    PURPLE,
    SOFT,
    TEAL,
    prepare_template,
)
from engines.workbench.bidpack_data import label, long_date, money

DRIVER_NAMES = {"vm_count": "Virtual machines", "application_count": "Applications", "database_count": "Databases"}
AUTHOR = "Azure AI Architect OS (synthetic draft)"
WHEN = datetime(2027, 1, 1)


def views(snap: dict, audience: str) -> dict:
    """The internal view is the customer view plus an explicit internal block; the customer view has no such key."""
    from engines.workbench.bidpack_data import customer_view

    view = customer_view(snap)
    if audience == "internal":
        view["internal"] = {
            "labour": snap["labour"],
            "rates": snap["rates"],
            "policy": snap["policy"],
            "positions": snap["positions"],
            "metrics": snap["estimate"]["metrics"],
            "scenarios": snap["estimate"]["scenarios"],
            "solver_status": snap["estimate"]["solver_status"],
            "estimate_stem": snap["estimate"]["stem"],
            "claims": snap["claims"],
            "gaps": snap["open_gaps"],
            "assumptions_status": snap["assumptions_status"],
            "unpriced": snap["unpriced"],
        }
    return view


def short_range(item: dict) -> str:
    return f"{long_date(item['start'])} to {long_date(item['end'])}"


# =============================== Word ===============================
def _shade(cell, colour: str) -> None:
    props = cell._tc.get_or_add_tcPr()
    shade = OxmlElement("w:shd")
    shade.set(qn("w:val"), "clear")
    shade.set(qn("w:color"), "auto")
    shade.set(qn("w:fill"), colour)
    props.append(shade)


def _table(doc, rows: list[list[str]], widths: list[float] | None = None) -> None:
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(value))
            run.font.size, run.font.name = Pt(9), "Segoe UI"
            if r == 0:
                run.bold = True
                run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                _shade(cell, NAVY)
            elif r % 2 == 0:
                _shade(cell, LIGHT)
    doc.add_paragraph()


def build_docx(path: Path, view: dict, meta: dict) -> None:
    doc = Document()
    for name, size, colour in (
        ("Normal", 10, INK),
        ("Heading 1", 16, NAVY),
        ("Heading 2", 12, TEAL),
        ("Title", 26, NAVY),
    ):
        style = doc.styles[name]
        style.font.name, style.font.size = "Segoe UI", Pt(size)
        style.font.color.rgb = RGBColor.from_string(colour)
        if name != "Normal":
            style.font.bold = True
    core = doc.core_properties
    core.title, core.author, core.last_modified_by = f"Solution proposal: {view['engagement']['title']}", AUTHOR, AUTHOR
    core.comments, core.keywords, core.created, core.modified = "", f"snapshot {meta['snapshot']}", WHEN, WHEN
    h = view["headline"]
    doc.add_paragraph(f"Solution proposal: {view['engagement']['title']}", style="Title")
    _table(
        doc,
        [
            ["Item", "Value"],
            ["Status", meta["status"]],
            ["Audience", meta["audience"].capitalize()],
            ["Version", f"Engagement version {view['version']}, snapshot {meta['snapshot']}"],
            ["Date", meta["date"]],
            ["Prepared for", view["engagement"]["customer_label"]],
        ],
    )
    doc.add_heading("1. Executive recommendation", 1)
    cal = view["calendar"]
    doc.add_paragraph(
        f"We recommend a phased migration to Azure, delivered in {h['weeks']} weeks from {long_date(cal['mobilisation'])}, "
        f"with at most {h['peak_team']} people working in any one week. The fixed price for labour is "
        f"{h['currency']} {h['price']}. Azure consumption is charged at cost and is shown separately."
    )
    if view["phases"]:
        doc.add_paragraph(
            "Delivery runs in "
            + ", ".join(f"{p['name'].lower()} (weeks {p['first_week']} to {p['last_week']})" for p in view["phases"])
            + "."
        )
    doc.add_heading("2. Scope", 1)
    doc.add_heading("In scope", 2)
    for a in view["scope_areas"]:
        if a["included"]:
            doc.add_paragraph(a["name"], style="List Bullet")
    out = [a for a in view["scope_areas"] if not a["included"]]
    doc.add_heading("Out of scope", 2)
    for a in out:
        doc.add_paragraph(f"{a['name']}: {a['reason']}", style="List Bullet")
    for e in view["excluded"]:
        doc.add_paragraph(e, style="List Bullet")
    if not out and not view["excluded"]:
        doc.add_paragraph("No exclusions are recorded.")
    doc.add_heading("Quantities the plan is built on", 2)
    _table(
        doc,
        [
            ["Item", "Quantity"],
            *[[DRIVER_NAMES.get(k, label(k)), f"{v['value']} {v['unit']}"] for k, v in view["drivers"].items()],
        ],
    )
    doc.add_heading("Requirements we are responding to", 2)
    _table(
        doc,
        [
            ["Reference", "Requirement", "Mandatory"],
            *[[r["id"], r["text"], "Yes" if r["mandatory"] else "No"] for r in view["requirements"]],
        ],
    )
    doc.add_heading("3. Architecture", 1)
    if view["decisions"]:
        _table(
            doc,
            [["Design area", "Our choice", "What it means", "Controls"],
             *[[d["point"], d["option"], d["summary"], "; ".join(d["controls"])] for d in view["decisions"]]],
        )  # fmt: skip
    else:
        doc.add_paragraph("No design choices are recorded yet.")
    doc.add_heading("4. Delivery approach", 1)
    _table(
        doc,
        [
            ["Phase", "Start", "End", "Weeks"],
            *[
                [p["name"], long_date(p["start"]), long_date(p["end"]), f"{p['first_week']} to {p['last_week']}"]
                for p in view["phases"]
            ],
        ],
    )
    doc.add_heading("Delivery gates", 2)
    _table(
        doc,
        [
            ["Gate", "Decided by", "Exit criteria"],
            *[[f"{g['id']} {g['name']}", g["approver"], "; ".join(g["exit"])] for g in view["gates"]],
        ],
    )
    doc.add_heading("Work packages", 2)
    _table(
        doc,
        [
            ["Work package", "Start", "End", "Deliverable"],
            *[
                [f"{w['id']} {w['description']}", long_date(w["start"]), long_date(w["end"]), w["deliverable"]]
                for w in view["work_packages"]
            ],
        ],
    )
    doc.add_heading("5. Commercials", 1)
    doc.add_paragraph(f"{view['price_basis']} Fixed labour price: {h['currency']} {h['price']}.")
    if view["consumption"]:
        _table(
            doc,
            [
                ["Service", "Region", "Quantity", "Usage assumption", "Billing"],
                *[
                    [
                        c["service"],
                        c["region"],
                        f"{c['quantity']} {c['unit']}",
                        c["usage_assumption"],
                        c["billing_interval"],
                    ]
                    for c in view["consumption"]
                ],
            ],
        )
    else:
        doc.add_paragraph("No Azure consumption lines have been entered yet.")
    for u in view["unpriced"]:
        doc.add_paragraph(f"Not yet priced: {u['option']} ({u['point']}).", style="List Bullet")
    doc.add_heading("6. Risks, assumptions and open points", 1)
    for q in view["answered"]:
        doc.add_paragraph(f"{q['question']} Answer: {q['answer']}", style="List Bullet")
    for c in view["to_confirm"]:
        doc.add_paragraph(f"To be confirmed before we commit: {c}", style="List Bullet")
    if not view["answered"] and not view["to_confirm"]:
        doc.add_paragraph("No open points are recorded.")
    doc.add_heading("7. Decisions we need from you", 1)
    for g in view["gates"]:
        doc.add_paragraph(f"{g['id']} {g['name']}: {g['approver']}", style="List Bullet")
    doc.add_heading("Appendix A. Microsoft Learn evidence", 1)
    if view["claims"]:
        for c in view["claims"]:
            doc.add_paragraph().add_run(c["statement"]).bold = True
            basis = "Corrected from the earlier draft" if c["stated_as"] == "corrected" else c["verdict"]
            doc.add_paragraph(f"Basis: {basis}. Conditions: {c['conditions'] or 'none stated'}.")
            for e in c["evidence"]:
                doc.add_paragraph(
                    f"Source: {e['title']}, section '{e['section']}', {e['url']} (retrieved {e['retrieved_at'][:10]})",
                    style="List Bullet",
                )
    else:
        doc.add_paragraph("No Microsoft statements have been verified for this pack yet.")
    if "internal" in view:
        _internal_appendix(doc, view)
    doc.save(str(path))


def _internal_appendix(doc, view: dict) -> None:
    i = view["internal"]
    L = i["labour"]
    doc.add_heading("Appendix B. Internal: cost build-up (not for customers)", 1)
    _table(
        doc,
        [["Line", "USD"], ["Delivery cost", money(L["delivery_cost"])], ["Contingency", money(L["contingency"])],
         ["Cost with contingency", money(L["cost_with_contingency"])], ["Target price", money(L["target_price"])],
         ["Target margin on price", money(L["target_margin"])]],
    )  # fmt: skip
    doc.add_paragraph(f"Price basis: {L['price_basis']}. Rounding: {L['rounding']}. Rates: {L['rate_source']}.")
    doc.add_paragraph(
        f"Solver status: {i['solver_status']}. Estimate {i['estimate_stem']}. Assumptions: {i['assumptions_status']}."
    )
    _table(
        doc,
        [
            ["Role", "Location", "Cost per day", "Bill per day"],
            *[[r["role"], r["location"], r["cost"], r["bill"]] for r in i["rates"]],
        ],
    )
    doc.add_heading("Internal: open gaps and unverified claims", 2)
    for g in i["gaps"]:
        doc.add_paragraph(f"{g['kind']}: {g['text']}", style="List Bullet")
    for c in i["claims"]:
        if c["verdict"] not in ("Verified", "Verified with conditions"):
            doc.add_paragraph(f"Claim {c['id']} is {c['verdict']}: {c['original']}", style="List Bullet")


# =============================== Excel ===============================
def build_xlsx(path: Path, view: dict, meta: dict) -> dict:
    book = xlsxwriter.Workbook(str(path), {"strings_to_formulas": False, "strings_to_urls": False})
    book.set_properties(
        {
            "title": f"Estimate and resource plan: {view['engagement']['title']}",
            "author": AUTHOR,
            "comments": "",
            "created": WHEN,
        }
    )
    head = book.add_format(
        {
            "bold": True,
            "font_name": "Segoe UI",
            "font_color": "#FFFFFF",
            "bg_color": "#1F3353",
            "border": 1,
            "text_wrap": True,
        }
    )
    cell = book.add_format({"font_name": "Segoe UI", "border": 1, "text_wrap": True, "valign": "top"})
    num = book.add_format({"font_name": "Segoe UI", "border": 1, "num_format": "#,##0.00"})
    bold = book.add_format({"font_name": "Segoe UI", "bold": True, "font_size": 14, "font_color": "#1F3353"})
    status = book.add_format({"font_name": "Segoe UI", "bold": True, "font_color": "#D13F55"})
    h = view["headline"]
    price = float(h["price"].replace(",", ""))

    def table(name: str, title: str, header: list[str], rows: list[list], widths: list[int] | None = None):
        sheet = book.add_worksheet(name)
        sheet.write(0, 0, title, bold)
        sheet.write(
            1, 0, f"{meta['status']} | snapshot {meta['snapshot']} | version {view['version']} | {meta['date']}", status
        )
        for c, text in enumerate(header):
            sheet.write_string(3, c, text, head)
            sheet.set_column(c, c, (widths or [24] * len(header))[c])
        for r, row in enumerate(rows, start=4):
            for c, value in enumerate(row):
                (
                    sheet.write_number
                    if isinstance(value, int | float) and not isinstance(value, bool)
                    else sheet.write_string
                )(r, c, value, num if isinstance(value, float) else cell)
        sheet.freeze_panes(4, 0)
        return sheet

    summary = table(
        "Summary", "Estimate and resource plan", ["Item", "Value"],
        [["Engagement", view["engagement"]["title"]], ["Audience", meta["audience"]], ["Status", meta["status"]],
         ["Snapshot", meta["snapshot"]], ["Engagement version", view["version"]], ["Date", meta["date"]],
         ["Weeks", h["weeks"]], ["Peak concurrent staffing", h["peak_team"]], ["Currency", h["currency"]]],
        [28, 70],
    )  # fmt: skip
    summary.write_string(13, 0, "Fixed labour price", cell)
    summary.write_number(13, 1, price, num)
    table("Inputs", "Inputs", ["Input", "Value", "Unit"],
          [[DRIVER_NAMES.get(k, label(k)), v["value"], v["unit"]] for k, v in view["drivers"].items()]
          + [["Mobilisation", long_date(view["calendar"]["mobilisation"]), "date"], ["Target end", long_date(view["calendar"]["target_end"]), "date"]],
          [30, 24, 14])  # fmt: skip
    table("WBS", "Work breakdown and timeline",
          ["Id", "Work package", "Phase", "Start", "End", "Weeks", "Deliverable", "Acceptance"],
          [[w["id"], w["description"], label(w["phase"]), long_date(w["start"]), long_date(w["end"]), f"{w['first_week']} to {w['last_week']}", w["deliverable"], w["acceptance"]] for w in view["work_packages"]],
          [10, 34, 16, 14, 14, 10, 30, 34])  # fmt: skip
    counts = view["weekly_headcount"]
    staffing = table("Staffing", "Weekly staffing (whole people)", ["Week", "People committed"],
                     [[i + 1, int(n)] for i, n in enumerate(counts)], [10, 18])  # fmt: skip
    staffing.write_string(3, 3, "Peak", head)
    staffing.write_formula(4, 3, f"=MAX(B5:B{4 + len(counts)})", cell, max(counts) if counts else 0)
    table("Assumptions", "Assumptions", ["Assumption", "Value"],
          [["Price basis", view["price_basis"]], ["Roles in the plan", ", ".join(view["roles"])]]
          + [[g["id"], f"{g['name']} - {g['approver']}"] for g in view["gates"]] + [[q["question"], q["answer"]] for q in view["answered"]],
          [40, 90])  # fmt: skip
    if view["consumption"]:
        table("Consumption", "Azure consumption (separate from labour)",
              ["Service", "Region", "Quantity", "Unit", "Usage assumption", "Billing interval"],
              [[c["service"], c["region"], c["quantity"], c["unit"], c["usage_assumption"], c["billing_interval"]] for c in view["consumption"]],
              [26, 14, 12, 12, 40, 16])  # fmt: skip
    if "internal" in view:
        _internal_sheets(book, table, view)
    price_sheet = table("Price", "Price", ["Line", f"{h['currency']}"], [["Fixed labour price", price]], [30, 18])
    recon_rows = [["Price on Summary equals Price sheet"], ["Peak staffing equals the largest weekly count"]]
    recon = table("Reconciliation", "Reconciliation (formulas)", ["Check", "Result"], recon_rows, [50, 16])
    recon.write_formula(4, 1, "=Summary!B14=Price!B5", cell, True)
    recon.write_formula(5, 1, f"=Summary!B9=MAX(Staffing!B5:B{4 + len(counts)})", cell, True)
    del price_sheet
    table("Evidence", "Microsoft Learn evidence", ["Statement used", "Basis", "Conditions", "Source", "Section", "Retrieved"],
          [[c["statement"], "Corrected" if c["stated_as"] == "corrected" else c["verdict"], c["conditions"] or "None stated",
            "; ".join(e["url"] for e in c["evidence"]), "; ".join(e["section"] for e in c["evidence"]),
            "; ".join(e["retrieved_at"][:10] for e in c["evidence"])] for c in view["claims"]],
          [50, 22, 40, 60, 30, 16])  # fmt: skip
    book.close()
    return {"price": price}


def _internal_sheets(book, table, view: dict) -> None:
    i = view["internal"]
    L = i["labour"]
    table("Effort", "Effort by position (internal)", ["Position", "Role", "First week", "Last week", "Committed days", "Paid hours", "Productive hours", "Idle hours"],
          [[p["position_id"], p["role"], p["first_week"], p["last_week"], p["committed_days"], float(p["paid_hours"]), float(p["productive_hours"]), float(p["unused_hours"])] for p in i["positions"]],
          [14, 24, 10, 10, 14, 12, 16, 12])  # fmt: skip
    table("Rates", "Day rates (internal, not for customers)", ["Role", "Location", "Cost per day", "Bill per day"],
          [[r["role"], r["location"], float(r["cost"]), float(r["bill"])] for r in i["rates"]], [26, 14, 14, 14])  # fmt: skip
    costs = table("Costs", "Costs and price build-up (internal)", ["Position", "Role", "Cost"],
                  [[p["position_id"], p["role"], float(p["cost"])] for p in i["positions"]], [14, 24, 16])  # fmt: skip
    n = len(i["positions"])
    costs.write_string(4 + n, 1, "Sum of position costs", book.add_format({"bold": True}))
    costs.write_formula(4 + n, 2, f"=SUM(C5:C{4 + n})", None, float(L["delivery_cost"]))
    table("Build-up", "Cost build-up (internal)", ["Line", "USD"],
          [["Delivery cost", float(L["delivery_cost"])], ["Contingency", float(L["contingency"])],
           ["Cost with contingency", float(L["cost_with_contingency"])], ["Target price", float(L["target_price"])],
           ["Target margin", float(L["target_margin"])]], [30, 18])  # fmt: skip


# =============================== PowerPoint ===============================
class BidDeck(Deck):
    def __init__(self, view: dict, meta: dict, footer: str) -> None:
        self.view, self.meta = view, meta
        self.prs = Presentation()
        self.layouts = prepare_template(self.prs, footer)
        core = self.prs.core_properties
        core.title, core.author, core.created, core.modified = (
            f"{view['engagement']['title']} ({meta['audience']})",
            AUTHOR,
            WHEN,
            WHEN,
        )
        core.last_modified_by = AUTHOR  # the template default names a person from the template's own history
        core.comments = ""
        self.number, self.slide = 0, None

    def notes(self, talk: str = "") -> None:
        m = self.meta
        self.slide.notes_slide.notes_text_frame.text = (
            (talk + " " if talk else "")
            + f"Source: snapshot {m['snapshot']}, engagement version {self.view['version']}, "
            f"audience {m['audience']}, {m['status']}, {m['date']}."
        )

    def cover(self, title: str, subtitle: str, stats: list[tuple[str, str, str]], kicker: str) -> None:
        self.slide = self.prs.slides.add_slide(self.layouts["Cover"])
        self.number += 1
        self.box(8.7, 0, 13.333 - 8.7, 7.5, fill=PANEL, shape=MSO_SHAPE.RECTANGLE)
        self.slide.shapes.title.text_frame.text = title
        self.slide.placeholders[1].text_frame.text = subtitle
        self.text(MARGIN, 0.7, 7, 0.4, kicker.upper(), size=12, bold=True, color=MINT)
        self.text(
            MARGIN,
            6.3,
            7.2,
            0.8,
            f"{self.meta['status']}. Snapshot {self.meta['snapshot']}, {self.meta['date']}.",
            size=11,
            color=FOOT_DARK,
        )
        for index, (value, text, kind) in enumerate(stats):
            top = 1.3 + index * 1.7
            self.icon(kind, 9.2, top + 0.2, d=0.8, bg=TEAL)
            self.text(10.2, top, 2.8, 0.9, value, size=44, bold=True, color="FFFFFF", font=HEAD)
            self.text(10.2, top + 0.95, 2.8, 0.4, text, size=14, bold=True, color=MINT)
        self.notes()


def build_deck(path: Path, view: dict, meta: dict) -> None:
    footer = f"{meta['status']} | {meta['audience']} | snapshot {meta['snapshot']} | synthetic data"
    d = BidDeck(view, meta, footer)
    h, cal = view["headline"], view["calendar"]
    title = view["engagement"]["title"]
    d.cover(
        "Azure migration proposal",
        clip(title, 60),
        [
            (str(h["weeks"]), "weeks", "calendar"),
            (str(h["peak_team"]), "people at the peak", "people"),
            (f"{len(view['phases'])}", "delivery phases", "flow"),
        ],
        "Proposal deck",
    )
    d.new("Customer problem", "What you asked for", "Requirements we are responding to.", accent="What you asked for")
    reqs = [r for r in view["requirements"] if r["mandatory"]][:4] or view["requirements"][:4]
    for index, r in enumerate(reqs):
        d.chip(
            MARGIN + (index % 2) * 6.15,
            2.5 + (index // 2) * 1.35,
            5.98,
            1.2,
            "target" if r["mandatory"] else "check",
            clip(r["text"], 95),
            bg=TEAL if index < 2 else PURPLE,
            size=13,
        )
    d.banner(
        MARGIN,
        5.4,
        CONTENT_W,
        0.85,
        "document",
        f"{len(view['requirements'])} requirements recorded, each traced to its source",
        size=15,
    )
    d.new(
        "Target outcome",
        f"Landing zone and migration in {h['weeks']} weeks",
        f"{long_date(cal['mobilisation'])} to {long_date(cal['target_end'])}.",
        accent=f"{h['weeks']} weeks",
    )
    vols = [(k, v) for k, v in view["drivers"].items()][:3]
    icons = {
        "vm_count": ("server", "virtual machines"),
        "application_count": ("window", "applications"),
        "database_count": ("database", "databases"),
    }
    for index, (k, v) in enumerate(vols):
        kind, name = icons.get(k, ("gear", k))
        d.tile(MARGIN + index * 4.1, 2.45, 3.93, 1.85, kind, str(v["value"]), name, "planning quantity", index == 0)
    d.chip(MARGIN, 4.7, 5.98, 1.1, "people", f"Peak team of {h['peak_team']} whole people", bg=TEAL)
    d.chip(MARGIN + 6.15, 4.7, 5.98, 1.1, "shield", "Delivery gates with named decision makers", bg=NAVY)
    d.new("Architecture", "Design choices and what they mean", None, accent="Design choices")
    layers = [
        (f"{x['point']}: {clip(x['option'], 48)}", fill, "FFFFFF")
        for x, fill in zip(view["decisions"][:6], [NAVY, PANEL, TEAL, BLUE, PURPLE, "3E5C86"], strict=False)
    ]
    if layers:
        d.layers(MARGIN + 0.8, 2.0, CONTENT_W - 1.6, 4.4, layers)
    else:
        d.banner(MARGIN, 3.0, CONTENT_W, 0.9, "warning", "No design choices recorded yet", colour=PURPLE)
    d.new("Scope", "What is in, and what is not", None, accent="in, and what is not")
    inc = [a["name"] for a in view["scope_areas"] if a["included"]][:7]
    out = [f"{a['name']}: {a['reason']}" for a in view["scope_areas"] if not a["included"]] + view["excluded"]
    d.header_card(MARGIN, 2.0, 6.0, 4.6, "In scope", "check", inc, band=TEAL, size=14)
    d.header_card(
        MARGIN + 6.2,
        2.0,
        5.9,
        4.6,
        "Out of scope",
        "cross",
        [clip(x, 80) for x in out[:5]] or ["Nothing excluded yet"],
        band=PURPLE,
        size=14,
    )
    d.new("Delivery plan", "Phases and decision gates", None, accent="decision gates")
    d.chevrons(
        MARGIN,
        2.1,
        CONTENT_W,
        0.9,
        [(p["name"], PHASE_RAMP[i % len(PHASE_RAMP)]) for i, p in enumerate(view["phases"][:7])],
    )
    rows = [
        ["Phase", "Start", "End"],
        *[[p["name"], long_date(p["start"]), long_date(p["end"])] for p in view["phases"][:7]],
    ]
    d.table(MARGIN, 3.3, 6.4, rows, [3, 2, 2], row_h=0.36, size=11)
    for index, g in enumerate(view["gates"][:6]):
        d.text(
            MARGIN + 6.9,
            3.3 + index * 0.55,
            5.4,
            0.5,
            f"{g['id']}  {clip(g['name'], 40)}",
            size=13,
            bold=index == 0,
            color=INK,
        )
    d.new(
        "Commercials",
        f"{h['currency']} {h['price']} fixed price for labour",
        "Azure consumption is charged at cost and shown separately.",
        accent=f"{h['currency']} {h['price']}",
    )
    d.tile(MARGIN, 2.6, 5.5, 2.0, "bars", h["price"], f"{h['currency']} fixed labour price", "", True)
    notes = ["Fixed price for labour", "Azure consumption at cost, separate"] + [
        f"Not yet priced: {clip(u['option'], 40)}" for u in view["unpriced"][:2]
    ]
    d.header_card(MARGIN + 5.8, 2.6, 6.3, 3.6, "Basis", "document", notes, band=NAVY, size=14)
    d.new(
        "Microsoft references",
        "What Microsoft documentation says",
        "Statements checked against Microsoft Learn.",
        accent="Microsoft documentation",
    )
    rows = [["Statement", "Basis", "Condition"]]
    for c in view["claims"][:5]:
        rows.append(
            [
                clip(c["statement"], 70),
                "Corrected" if c["stated_as"] == "corrected" else c["verdict"],
                clip(c["conditions"] or "None stated", 60),
            ]
        )
    if len(rows) == 1:
        rows.append(["No statements verified yet", "", ""])
    d.table(MARGIN, 2.5, CONTENT_W, rows, [5, 2, 4], row_h=0.5, size=11)
    sources = sorted(
        {
            e["url"].split("/")[2] + "/" + "/".join(e["url"].split("/")[3:5])
            for c in view["claims"]
            for e in c["evidence"]
        }
    )
    d.text(
        MARGIN,
        6.2,
        CONTENT_W,
        0.6,
        "Sources: "
        + ", ".join(sources[:3])
        + (f" and {len(sources) - 3} more" if len(sources) > 3 else "")
        + ". Retrieval dates are in the proposal appendix.",
        size=11,
        color=INK,
    )
    d.new("Next decision", "What we need from you", None, accent="from you")
    for index, g in enumerate(view["gates"][:3]):
        d.header_card(
            MARGIN + index * 4.1,
            2.1,
            3.93,
            2.6,
            f"{g['id']} {clip(g['name'], 22)}",
            "flag",
            [g["approver"], clip(g["exit"][0], 60) if g["exit"] else ""],
            band=[TEAL, NAVY, PURPLE][index],
        )
    d.banner(
        MARGIN,
        5.3,
        CONTENT_W,
        0.9,
        "check",
        "Confirm scope, quantities and the first gate to start mobilisation",
        size=15,
    )
    if "internal" in view:
        L = view["internal"]["labour"]
        d.new(
            "Internal only", "Cost, contingency and margin", "Not for customers.", dark=True, accent="Cost, contingency"
        )
        for index, (kind, value, text) in enumerate(
            [
                ("bars", money(L["delivery_cost"]), "delivery cost"),
                ("shield", money(L["contingency"]), "contingency"),
                ("target", money(L["target_margin"]), "target margin"),
            ]
        ):
            d.tile(MARGIN + index * 4.1, 2.6, 3.93, 1.9, kind, value, text, "USD", False)
    d.prs.save(str(path))


def build_visuals(path: Path, view: dict, meta: dict) -> None:
    footer = f"{meta['status']} | {meta['audience']} | snapshot {meta['snapshot']} | synthetic data"
    d = BidDeck(view, meta, footer)
    h, cal = view["headline"], view["calendar"]
    phases = view["phases"]
    d.new(
        "Executive one-pager",
        f"{h['weeks']} weeks to a governed Azure platform",
        f"{long_date(cal['mobilisation'])} to {long_date(cal['target_end'])}",
        accent=f"{h['weeks']} weeks",
    )
    for index, (kind, value, text) in enumerate(
        [
            ("calendar", str(h["weeks"]), "weeks"),
            ("people", str(h["peak_team"]), "people at the peak"),
            ("bars", h["price"], f"{h['currency']} fixed labour price"),
        ]
    ):
        d.tile(MARGIN + index * 4.1, 2.4, 3.93, 1.9, kind, value, text, "", index == 0)
    d.chevrons(
        MARGIN, 4.7, CONTENT_W, 0.85, [(p["name"], PHASE_RAMP[i % len(PHASE_RAMP)]) for i, p in enumerate(phases[:7])]
    )
    d.text(
        MARGIN,
        5.85,
        CONTENT_W,
        0.7,
        f"Whole people, one continuous block each. {len(view['gates'])} decision gates. Source note: snapshot {meta['snapshot']}; Microsoft statements are listed in the proposal appendix.",
        size=12,
        color=INK,
    )
    d.new("Before and after", "From datacentre estate to Azure landing zone", None, accent="Azure landing zone")
    vm = view["drivers"].get("vm_count", {"value": "?", "unit": "vm"})
    first_cut = next((w for w in view["work_packages"] if "migration" in w["phase"]), None)
    d.before_after(
        MARGIN, 2.2, CONTENT_W, 2.7,
        ("Before", f"{vm['value']} VMs", "Estate in the datacentre, assessed in the first phase.", PURPLE, "server"),
        ("After", f"{h['weeks']} weeks", f"Landing zone, waves and handover, ending {long_date(cal['target_end'])}.", TEAL, "cloud"),
    )  # fmt: skip
    if first_cut:
        d.chip(MARGIN, 5.3, 5.98, 1.0, "calendar", f"Migration starts {long_date(first_cut['start'])}", bg=NAVY)
    d.chip(MARGIN + 6.15, 5.3, 5.98, 1.0, "shield", f"{len(view['gates'])} gates control every wave", bg=TEAL)
    d.prs.save(str(path))


# =============================== SVG infographic ===============================
def _wrap(text: str, size: int, width: float) -> list[str]:
    per_line = max(int(width / (size * 0.52)), 8)
    lines, current = [], ""
    for word in text.split():
        if len(current) + len(word) + 1 > per_line:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    return [*lines, current] if current else lines


def build_infographic(path: Path, view: dict, meta: dict) -> None:
    W, H = 1200, "__H__"
    h, cal = view["headline"], view["calendar"]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-labelledby="t d">',
        f'<title id="t">Delivery sequence: {escape(view["engagement"]["title"])}</title>',
        f'<desc id="d">{h["weeks"]} weeks, peak team {h["peak_team"]}, phases: {escape(", ".join(p["name"] for p in view["phases"]))}</desc>',
        '<style>text{font-family:"Segoe UI",Arial,sans-serif}</style>',
        f'<rect width="{W}" height="{H}" fill="#F4F3F5"/>',
        f'<rect width="{W}" height="260" fill="#1F3353"/>',
        '<text x="60" y="80" font-size="22" font-weight="700" fill="#A8D4EC">DELIVERY SEQUENCE</text>',
    ]
    for i, line in enumerate(
        _wrap(f"{view['engagement']['title']}: {h['weeks']} weeks to a governed Azure platform", 44, 1080)[:2]
    ):
        out.append(
            f'<text x="60" y="{140 + i * 54}" font-size="44" font-weight="700" fill="#FFFFFF">{escape(line)}</text>'
        )
    out.append(
        f'<text x="60" y="235" font-size="22" fill="#C9D8EA">{escape(long_date(cal["mobilisation"]))} to {escape(long_date(cal["target_end"]))}</text>'
    )
    tiles = [
        (str(h["weeks"]), "weeks"),
        (str(h["peak_team"]), "people at the peak"),
        (h["price"], f"{h['currency']} fixed labour price"),
    ]
    for i, (value, text) in enumerate(tiles):
        x = 60 + i * 370
        out += [f'<rect x="{x}" y="300" width="340" height="170" rx="14" fill="#FFFFFF"/>',
                f'<rect x="{x}" y="300" width="10" height="170" rx="4" fill="{["#0078D4", "#6264A7", "#1F3353"][i]}"/>',
                f'<text x="{x + 34}" y="390" font-size="{56 if len(value) < 8 else 40}" font-weight="700" fill="#1F3353">{escape(value)}</text>',
                f'<text x="{x + 34}" y="440" font-size="22" fill="#505050">{escape(text)}</text>']  # fmt: skip
    phases = view["phases"][:7]
    out.append('<text x="60" y="540" font-size="28" font-weight="700" fill="#1F3353">Delivery sequence</text>')
    colours = ["#1F3353", "#0078D4", "#6264A7", "#2A446F", "#D13F55", "#0067B8", "#3E5C86"]
    total = max(max((p["last_week"] for p in phases), default=1), int(h["weeks"]))
    for i, p in enumerate(phases):
        y = 580 + i * 78
        x0 = 260 + (p["first_week"] - 1) / total * 800
        w = max((p["last_week"] - p["first_week"] + 1) / total * 800, 70)
        out += [f'<text x="60" y="{y + 36}" font-size="22" font-weight="600" fill="#323139">{escape(p["name"])}</text>',
                f'<rect x="260" y="{y}" width="800" height="52" rx="8" fill="#FFFFFF"/>',
                f'<rect x="{x0:.0f}" y="{y}" width="{w:.0f}" height="52" rx="8" fill="{colours[i % len(colours)]}"/>',
                f'<text x="{x0 + 12:.0f}" y="{y + 34}" font-size="20" font-weight="600" fill="#FFFFFF">wk {p["first_week"]}-{p["last_week"]}</text>']  # fmt: skip
    base = 580 + len(phases) * 78 + 40
    out.append(f'<text x="60" y="{base}" font-size="28" font-weight="700" fill="#1F3353">Decision gates</text>')
    for i, g in enumerate(view["gates"][:6]):
        x, y = 60 + (i % 3) * 370, base + 30 + (i // 3) * 150
        out += [f'<rect x="{x}" y="{y}" width="340" height="130" rx="12" fill="#FFFFFF"/>',
                f'<circle cx="{x + 40}" cy="{y + 40}" r="24" fill="#0078D4"/>',
                f'<text x="{x + 40}" y="{y + 48}" font-size="20" font-weight="700" fill="#FFFFFF" text-anchor="middle">{escape(g["id"])}</text>']  # fmt: skip
        for j, line in enumerate(_wrap(g["name"], 20, 250)[:3]):
            out.append(
                f'<text x="{x + 80}" y="{y + 38 + j * 26}" font-size="20" font-weight="600" fill="#323139">{escape(line)}</text>'
            )
        out.append(f'<text x="{x + 24}" y="{y + 112}" font-size="17" fill="#505050">{escape(g["approver"])}</text>')
    confirmed = [c for c in view["claims"] if c["stated_as"] == "confirmed"]
    corrected = [c for c in view["claims"] if c["stated_as"] == "corrected"]
    note_y = base + 30 + 2 * 150 + 30
    out.append(f'<rect x="60" y="{note_y}" width="1080" height="110" rx="12" fill="#1F3353"/>')
    out.append(
        f'<text x="90" y="{note_y + 46}" font-size="24" font-weight="700" fill="#FFFFFF">Microsoft statements checked: {len(confirmed)} confirmed, {len(corrected)} corrected</text>'
    )
    sources = sorted({e["url"] for c in view["claims"] for e in c["evidence"]})
    note = "Sources: learn.microsoft.com" + (
        f" ({len(sources)} pages, retrieval dates in the proposal appendix)" if sources else ""
    )
    out.append(f'<text x="90" y="{note_y + 84}" font-size="19" fill="#C9D8EA">{escape(note)}</text>')
    out.append(
        f'<text x="60" y="{note_y + 110 + 50}" font-size="18" fill="#505050">{escape(meta["status"])} | snapshot {escape(meta["snapshot"])} | version {view["version"]} | {escape(meta["date"])} | synthetic data</text>'
    )
    out.append("</svg>")
    height = note_y + 110 + 90
    path.write_text("\n".join(out).replace("__H__", str(height)), encoding="utf-8")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9-]+", "-", text.lower()).strip("-")


__all__ = [
    "PURPLE",
    "SOFT",
    "build_deck",
    "build_docx",
    "build_infographic",
    "build_visuals",
    "build_xlsx",
    "views",
]
