"""Solution deck for the synthetic demo.

Story: situation, approach, plan and team, risks and options, decisions. Every number comes from the stored estimate,
so the deck, the RL workbook and the estimate workbook agree. Nothing is invented: content the data cannot supply is
shown as not yet defined. Colours and fonts come from the presentation theme; icons are editable native shapes.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

from engines.deck.icons import draw_icon
from engines.deck.theme import (
    AMBER,
    BLUE,
    CONTENT_W,
    FONT,
    FOOT_DARK,
    GREY,
    HEAD,
    INK,
    LIGHT,
    LINE,
    MARGIN,
    MINT,
    NAVY,
    PANEL,
    PURPLE,
    RED,
    SOFT,
    TEAL,
    paint,
    prepare_template,
)
from engines.excel import WorkbookData
from engines.rl.workbook import LOCATION, RlInputs, scope_sections
from engines.staffing import block
from engines.validation.registry import Assumptions, RlProfile

# Phase colours come from the reference palette, not the RL workbook profile, so each keeps white-text contrast.
PHASE_RAMP = [NAVY, TEAL, BLUE, PANEL, PURPLE, "0067B8", "5A5AA0", "3E5C86"]


@dataclass(frozen=True)
class DeckInputs:
    data: WorkbookData
    assumptions: Assumptions
    profile: RlProfile
    stem: str  # estimate file stem, for the source notes


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: text.rfind(" ", 0, limit)] + "..."


class Deck:
    def __init__(self, inputs: DeckInputs) -> None:
        self.inputs = inputs
        self.prs = Presentation()
        self.layouts = prepare_template(self.prs)
        self.prs.core_properties.title = f"Solution deck: {inputs.data.engagement_id} (synthetic)"
        self.prs.core_properties.author = "Azure AI Architect OS (draft)"
        self.prs.core_properties.last_modified_by = "Azure AI Architect OS (draft)"
        self.prs.core_properties.created = datetime(2027, 1, 1)
        self.prs.core_properties.modified = datetime(2027, 1, 1)
        self.number = 0
        self.slide = None

    # ----- primitives -----
    def text(
        self,
        x,
        y,
        w,
        h,
        content,
        size=12,
        bold=False,
        color=INK,
        align=PP_ALIGN.LEFT,
        anchor=MSO_ANCHOR.TOP,
        spacing=None,
        font=FONT,
    ):
        box = self.slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        frame = box.text_frame
        frame.word_wrap = True
        frame.vertical_anchor = anchor
        frame.margin_left = frame.margin_right = Inches(0.04)
        frame.margin_top = frame.margin_bottom = Inches(0.02)
        paragraphs = content if isinstance(content, list) else [content]
        for index, item in enumerate(paragraphs):
            paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
            paragraph.alignment = align
            if spacing:
                paragraph.space_after = Pt(spacing)
            runs = item if isinstance(item, list) else [(item, {})]
            for piece, style in runs:
                run = paragraph.add_run()
                run.text = piece
                run.font.name = font
                run.font.size = Pt(style.get("size", size))
                run.font.bold = style.get("bold", bold)
                paint(run.font.color, style.get("color", color))
        return box

    def box(self, x, y, w, h, fill=LIGHT, line=None, radius=0.06, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
        item = self.slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
        if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            item.adjustments[0] = radius
        item.shadow.inherit = False
        if fill:
            item.fill.solid()
            paint(item.fill.fore_color, fill)
        else:
            item.fill.background()
        if line:
            paint(item.line.color, line)
            item.line.width = Pt(0.75)
        else:
            item.line.fill.background()
        return item

    def label(self, shape, content, size=10, bold=True, color="FFFFFF", align=PP_ALIGN.CENTER):
        frame = shape.text_frame
        frame.word_wrap = True
        frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        frame.margin_left = frame.margin_right = Inches(0.04)
        frame.margin_top = frame.margin_bottom = Inches(0.01)
        paragraph = frame.paragraphs[0]
        paragraph.alignment = align
        run = paragraph.add_run()
        run.text = content
        run.font.name, run.font.size, run.font.bold = FONT, Pt(size), bold
        paint(run.font.color, color)

    def notes(self, talk: str = "") -> None:
        data = self.inputs.data
        note = (
            f"Source: estimate {self.inputs.stem}, engagement {data.engagement_id}, canonical version {data.version}."
        )
        self.slide.notes_slide.notes_text_frame.text = (talk + " " if talk else "") + note

    def _title(self, title: str, accent: str | None, dark: bool) -> None:
        paragraph = self.slide.shapes.title.text_frame.paragraphs[0]
        parts = title.split(accent, 1) if accent and accent in title else [title]
        pieces = [(parts[0], False)] + ([(accent, True), (parts[1], False)] if len(parts) == 2 else [])
        for piece, highlight in pieces:
            if piece:
                run = paragraph.add_run()
                run.text = piece
                if highlight:
                    paint(run.font.color, MINT if dark else TEAL)

    def new(self, kicker, title, subtitle=None, talk="", dark=False, accent=None):
        self.slide = self.prs.slides.add_slide(self.layouts["Dark content" if dark else "Content"])
        self.number += 1
        self._title(title, accent, dark)
        self.text(MARGIN, 0.35, 8, 0.3, kicker.upper(), size=12, bold=True, color=MINT if dark else TEAL)
        if subtitle:
            self.text(MARGIN, 1.85, CONTENT_W, 0.5, subtitle, size=14, color=SOFT if dark else GREY)
        self.notes(talk)

    def divider(self, module, title, subtitle, kind, talk=""):
        self.slide = self.prs.slides.add_slide(self.layouts["Divider"])
        self.number += 1
        self.slide.shapes.title.text_frame.text = title
        self.slide.placeholders[1].text_frame.text = subtitle
        self.text(MARGIN, 2.0, 6, 0.4, module.upper(), size=14, bold=True, color=MINT)
        self.box(9.3, 1.6, 3.6, 3.6, fill=PANEL, line=None, shape=MSO_SHAPE.OVAL).name = "backdrop for icon"
        self.icon(kind, 9.8, 2.1, 2.6, bg=TEAL)
        self.notes(talk)

    # ----- visual components -----
    def icon(self, kind, x, y, d=0.6, bg=TEAL, fg="FFFFFF"):
        return draw_icon(self.slide, kind, x, y, d, bg, fg)

    def tile(self, x, y, w, h, kind, value, label, small="", dark=False, bg=TEAL):
        """Icon, one big number, a short label: the main way this deck states a fact."""
        self.box(x, y, w, h, fill=NAVY if dark else LIGHT, radius=0.06)
        self.icon(kind, x + 0.25, y + 0.25, 0.75, bg=MINT if dark else bg, fg=NAVY if dark else "FFFFFF")
        self.text(
            x + 1.1,
            y + 0.15,
            w - 1.25,
            0.95,
            value,
            size=34,
            bold=True,
            color=MINT if dark else TEAL,
            font=HEAD,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        self.text(x + 0.25, y + 1.12, w - 0.4, 0.35, label, size=14, bold=True, color="FFFFFF" if dark else NAVY)
        if small:
            self.text(x + 0.25, y + 1.47, w - 0.4, max(h - 1.5, 0.3), small, size=11, color=SOFT if dark else GREY)

    def chip(self, x, y, w, h, kind, content, bg=TEAL, size=14, dark=False):
        """One short statement with an icon."""
        self.box(x, y, w, h, fill=PANEL if dark else LIGHT, radius=0.1)
        d = min(0.6, h - 0.2)
        self.icon(kind, x + 0.18, y + (h - d) / 2, d, bg=bg)
        self.text(
            x + 0.3 + d,
            y + 0.05,
            w - d - 0.45,
            h - 0.1,
            content,
            size=size,
            color="FFFFFF" if dark else INK,
            anchor=MSO_ANCHOR.MIDDLE,
        )

    def banner(self, x, y, w, h, kind, content, colour=TEAL, size=15):
        """The one takeaway of a slide, on a coloured pill."""
        self.box(x, y, w, h, fill=colour, radius=0.5)
        d = h - 0.24
        self.icon(kind, x + 0.2, y + 0.12, d, bg="FFFFFF", fg=colour)
        self.text(
            x + 0.4 + d,
            y + 0.05,
            w - d - 0.7,
            h - 0.1,
            content,
            size=size,
            bold=True,
            color="FFFFFF",
            anchor=MSO_ANCHOR.MIDDLE,
        )

    def header_card(self, x, y, w, h, title, kind, lines, band=TEAL, size=14):
        """Card with a coloured header band, a small icon and short lines."""
        self.box(x, y, w, h, fill=LIGHT, radius=0.03)
        head = self.box(x, y, w, 0.62, fill=band, radius=0.12)
        self.label(head, "", size=12)
        self.text(
            x + 0.2,
            y + 0.06,
            w - 1.0,
            0.5,
            title,
            size=16,
            bold=True,
            color="FFFFFF",
            font=HEAD,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        self.icon(kind, x + w - 0.62, y + 0.1, 0.42, bg="FFFFFF", fg=band)
        self.text(x + 0.2, y + 0.85, w - 0.4, h - 0.95, lines, size=size, color=INK, spacing=8)

    def before_after(self, x, y, w, h, left, right):
        """Two states with an arrow between them. Each side is (label, value, caption, colour, icon)."""
        half = (w - 1.0) / 2
        for index, (label, value, caption, colour, kind) in enumerate((left, right)):
            bx = x + index * (half + 1.0)
            self.box(bx, y, half, h, fill=LIGHT, radius=0.05)
            self.icon(kind, bx + 0.3, y + 0.3, 0.8, bg=colour)
            self.text(bx + 1.3, y + 0.25, half - 1.5, 0.4, label, size=14, bold=True, color=GREY)
            self.text(bx + 1.3, y + 0.6, half - 1.5, 0.9, value, size=36, bold=True, color=colour, font=HEAD)
            self.text(bx + 0.3, y + 1.7, half - 0.6, h - 1.8, caption, size=14, color=INK)
        arrow = self.box(x + half + 0.15, y + h / 2 - 0.3, 0.7, 0.6, fill=NAVY, shape=MSO_SHAPE.RIGHT_ARROW)
        arrow.name = "arrow"

    def steps(self, x, y, w, items, colour=TEAL):
        """Numbered steps along a line. Each item is (title, text)."""
        width = w / len(items)
        line = self.box(x + 0.3, y + 0.28, w - width + 0.1, 0.04, fill=LINE, shape=MSO_SHAPE.RECTANGLE)
        line.name = "step line"
        for index, (head, text) in enumerate(items):
            sx = x + index * width
            circle = self.box(sx, y, 0.6, 0.6, fill=colour if index % 2 == 0 else NAVY, shape=MSO_SHAPE.OVAL)
            self.label(circle, str(index + 1), size=18)
            self.box(sx, y + 0.85, width - 0.15, 1.9, fill=LIGHT, radius=0.05)
            self.text(sx + 0.15, y + 0.95, width - 0.45, 0.6, head, size=16, bold=True, color=NAVY, font=HEAD)
            self.text(sx + 0.15, y + 1.6, width - 0.45, 1.5, text, size=14, color=INK)

    def chevrons(self, x, y, w, h, items):
        """A process row. Each item is (label, colour)."""
        width = (w + 0.12 * (len(items) - 1)) / len(items)
        for index, (label, colour) in enumerate(items):
            shape = self.box(
                x + index * (width - 0.12),
                y,
                width,
                h,
                fill=colour,
                shape=MSO_SHAPE.PENTAGON if index == 0 else MSO_SHAPE.CHEVRON,
            )
            shape.adjustments[0] = 0.3
            self.label(shape, label, size=13)

    def layers(self, x, y, w, h, items):
        """A stack that widens downwards. Each item is (text, fill, text colour)."""
        gap = 0.12
        layer_h = (h - gap * (len(items) - 1)) / len(items)
        for index, (content, fill, colour) in enumerate(items):
            width = w * (0.5 + 0.5 * index / max(len(items) - 1, 1))
            layer = self.box(x + (w - width) / 2, y + index * (layer_h + gap), width, layer_h, fill=fill, radius=0.2)
            self.label(layer, content, size=16, color=colour)

    def checklist(self, x, y, w, h, heading, kind, colour, items):
        self.box(x, y, w, h, fill=LIGHT, radius=0.04)
        self.icon(kind, x + 0.2, y + 0.1, 0.55, bg=colour)
        self.text(
            x + 0.9,
            y + 0.15,
            w - 1.2,
            0.5,
            heading,
            size=20,
            bold=True,
            color=NAVY,
            font=HEAD,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        for row, item in enumerate(items):
            self.icon(kind, x + 0.3, y + 0.9 + row * 0.39, 0.3, bg=colour)
            self.text(
                x + 0.75, y + 0.86 + row * 0.39, w - 1.0, 0.38, item, size=15, color=INK, anchor=MSO_ANCHOR.MIDDLE
            )

    def table(self, x, y, w, rows, widths, row_h=0.34, size=10, header_fill=NAVY, align_right=(), first_bold=False):
        shape = self.slide.shapes.add_table(
            len(rows), len(rows[0]), Inches(x), Inches(y), Inches(w), Inches(row_h * len(rows))
        )
        table = shape.table
        total = sum(widths)
        for col, width in enumerate(widths):
            table.columns[col].width = Emu(int(Inches(w) * width / total))
        for r, row in enumerate(rows):
            table.rows[r].height = Inches(row_h)
            for c, value in enumerate(row):
                cell = table.cell(r, c)
                cell.margin_left = cell.margin_right = Inches(0.06)
                cell.margin_top = cell.margin_bottom = Inches(0.02)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.fill.solid()
                paint(cell.fill.fore_color, header_fill if r == 0 else (LIGHT if r % 2 == 0 else "FFFFFF"))
                paragraph = cell.text_frame.paragraphs[0]
                paragraph.alignment = PP_ALIGN.RIGHT if c in align_right else PP_ALIGN.LEFT
                run = paragraph.add_run()
                run.text = str(value) if str(value) else " "
                run.font.name, run.font.size = FONT, Pt(size)
                run.font.bold = r == 0 or (first_bold and c == 0)
                paint(run.font.color, "FFFFFF" if r == 0 else INK)
        return table


def build_deck(inputs: DeckInputs, path: Path) -> dict:
    deck = Deck(inputs)
    data, a, profile = inputs.data, inputs.assumptions, inputs.profile
    problem, schedule, summary = data.problem, data.schedule, data.summary
    count = len(problem.weeks)
    positions = {p.position.position_id: p for p in problem.positions}
    used = [s for s in schedule.positions if any(s.weeks)]
    role_of = {s.position_id: positions[s.position_id].position.role for s in used}
    full_week = max(w.capacity_units for w in problem.weeks)
    locations = {r.role: LOCATION[r.location] for r in a.day_rates}
    stage = schedule.report["stages"][0]
    person_weeks = sum(sum(s.weeks) for s in used)
    productive_pw = sum(sum(s.work.values()) for s in used) / full_week
    utilisation = productive_pw / person_weeks
    unused = person_weeks - productive_pw
    onsite_pw = sum(sum(s.weeks) for s in used if locations[role_of[s.position_id]] == "Onsite")
    cal = a.calendar
    tasks = data.work.tasks
    spec_tasks = {t.spec.id: t.spec for t in tasks}
    worked: dict[str, set[int]] = {}
    for s in used:
        for (task, week), _ in s.work.items():
            worked.setdefault(task, set()).add(week)
    scenarios = {row["scenario"]: row for row in data.scenarios}
    sections = scope_sections(RlInputs(data, a, profile, ""))
    last_week = max(block(s.weeks)[1] for s in used) + 1
    quantities = {name: text.split(".")[0] for name, text in sections["volumetrics"]}
    phases = [p for p in profile.phases if any(t.spec.phase == p.id for t in tasks)]
    role_order = [r for r in profile.roles if any(role_of[s.position_id] == r for s in used)]
    cutover_weeks = [w for t in worked if spec_tasks[t].cutover for w in worked[t]]
    delay = scenarios.get("delay", {})
    delay_fits = delay.get("status") != "infeasible"

    # 1 Cover
    deck.slide = deck.prs.slides.add_slide(deck.layouts["Cover"])
    deck.number += 1
    deck.box(8.7, 0, 13.333 - 8.7, 7.5, fill=PANEL, shape=MSO_SHAPE.RECTANGLE)
    deck.slide.shapes.title.text_frame.text = "Azure migration: delivery plan and resource loading"
    deck.slide.placeholders[1].text_frame.text = (
        f"{quantities.get('Virtual machines', '?')} VMs, {quantities.get('Applications', '?')} applications and "
        f"{quantities.get('Databases', '?')} databases, staffed with whole people"
    )
    deck.text(MARGIN, 0.7, 7, 0.4, "SYNTHETIC DEMONSTRATION | INTERNAL DRAFT", size=12, bold=True, color=MINT)
    deck.text(
        MARGIN,
        6.3,
        7.2,
        0.8,
        "All quantities, rates and role labels are made up. Not a quotation or a commercial "
        "approval. Every figure comes from the stored estimate.",
        size=11,
        color=FOOT_DARK,
    )
    for index, (value, label, kind) in enumerate(
        [
            (str(count), "weeks", "calendar"),
            (str(len(used)), "positions", "person"),
            (str(summary.peak_headcount), "in the busiest week", "people"),
        ]
    ):
        top = 1.3 + index * 1.7
        deck.icon(kind, 9.2, top + 0.2, d=0.8, bg=TEAL)
        deck.text(10.2, top, 2.8, 0.9, value, size=48, bold=True, color="FFFFFF", font=HEAD)
        deck.text(10.2, top + 0.95, 2.8, 0.4, label, size=14, bold=True, color=MINT)
    deck.notes(
        "Open with the three numbers: how long, how many positions, and how many people at the peak. "
        "Everything is made up for the demonstration."
    )

    # 2 How to use this deck
    deck.new(
        "How to use this deck",
        "One estimate, five modules, one decision",
        "Written to be presented in about twenty minutes.",
        talk="Explain the flow: situation, approach, plan and team, risks, decisions. The talk track is in the notes "
        "of every slide. Stress that all inputs are made up.",
        accent="One estimate",
    )
    guide = [
        (
            "Purpose",
            "target",
            TEAL,
            ["Show the delivery plan and the whole-person staffing", "Every figure comes from one stored estimate"],
        ),
        ("Flow", "flow", NAVY, ["Situation and approach", "Plan and team", "Risks, options and decisions"]),
        (
            "Status",
            "warning",
            PURPLE,
            ["Synthetic: all inputs are made up", "Draft for owner review", "No approval is implied"],
        ),
    ]
    for index, (head, kind, colour, lines) in enumerate(guide):
        deck.header_card(MARGIN + index * 4.1, 2.45, 3.93, 2.9, head, kind, lines, band=colour)
    deck.banner(
        MARGIN, 5.65, CONTENT_W, 0.85, "document", "The talk track is in the notes of every slide", colour=TEAL, size=15
    )

    # 3 Executive summary
    deck.new(
        "Executive summary",
        f"{count} weeks, {len(used)} whole-person positions",
        "Six months did not fit.",
        talk=f"The plan needs {count} weeks and {len(used)} positions, with at most {summary.peak_headcount} people in "
        "one week. The best plan found is not proven cheapest, and the inputs are made up.",
        accent=f"{count} weeks",
    )
    tiles = [
        ("calendar", str(count), "weeks", f"{cal.mobilisation_date:%d %b} to {cal.target_end_date:%d %b %Y}", True),
        ("people", str(person_weeks), "person-weeks", f"{len(used)} positions, peak {summary.peak_headcount}", False),
        ("clock", f"{float(summary.assigned_hours):,.0f}", "planned hours", f"{len(tasks)} work items", False),
        ("bars", f"{utilisation:.0%}", "utilisation", "planned work over allocated time", False),
    ]
    for index, (kind, value, label, small, dark) in enumerate(tiles):
        deck.tile(MARGIN + index * 3.08, 2.4, 2.9, 1.95, kind, value, label, small, dark)
    chips = [
        ("check", f"Best plan found, not proven cheapest (gap {stage['gap']:.0%})", TEAL),
        ("warning", "Inputs are made up: validate before commitment", PURPLE),
        ("shield", "Effort only: no rates or prices", NAVY),
    ]
    for index, (kind, content, colour) in enumerate(chips):
        deck.chip(MARGIN + index * 4.1, 4.75, 3.93, 1.2, kind, content, bg=colour, size=14)

    # Module 1: situation
    deck.divider(
        "Module 1",
        "Situation",
        "What is migrated, and what does not fit",
        "server",
        talk="Module one sets the scene: the starting quantities and the deadline problem.",
    )

    deck.new(
        "Starting point",
        "Three provisional quantities drive the plan",
        "From the synthetic RFP excerpt. No inventory validates them.",
        talk="Five hundred VMs, one hundred applications and fifty databases are planning quantities only. "
        "The weekly migration limits are assumptions and the first thing to validate.",
        accent="Three provisional quantities",
    )
    for index, (kind, key, label) in enumerate(
        [
            ("server", "Virtual machines", "virtual machines"),
            ("window", "Applications", "applications"),
            ("database", "Databases", "databases"),
        ]
    ):
        deck.tile(
            MARGIN + index * 4.1,
            2.4,
            3.93,
            1.75,
            kind,
            quantities.get(key, "?"),
            label,
            "provisional quantity",
            index == 0,
        )
    limits = ", ".join(f"{v:,} {k}s" for k, v in a.weekly_concurrency_limits.items())
    facts = [
        ("calendar", f"{count} weeks from {cal.mobilisation_date:%d %b %Y}"),
        ("clock", f"{len(cal.public_holidays)} public holidays cut capacity, not continuity"),
        ("gear", f"Weekly migration limit: {limits}"),
        ("warning", "No production cutover in the change freeze"),
    ]
    for index, (kind, content) in enumerate(facts):
        deck.chip(
            MARGIN + (index % 2) * 6.15,
            4.5 + (index // 2) * 1.2,
            5.98,
            1.0,
            kind,
            content,
            bg=TEAL if index < 3 else PURPLE,
        )

    reason = re.search(r"WBS-\d+ cannot finish by week \d+", delay.get("note", ""))
    deck.new(
        "Schedule rationale",
        "Six months does not fit; nine months has no spare time",
        "Results come from the scheduler, not from judgement.",
        talk="Even with every position working in parallel, hypercare cannot start before week 27 of 26. "
        f"The nine-month plan fits and ends in week {last_week}, with no spare time.",
        accent="Six months does not fit",
    )
    deck.before_after(
        MARGIN,
        2.4,
        CONTENT_W,
        2.7,
        (
            "Six months",
            "Does not fit",
            "Hypercare could not start before week 27 of 26, even with every position working in parallel.",
            RED,
            "cross",
        ),
        (
            f"{count} weeks",
            "Fits",
            f"The cheapest plan found ends in week {last_week} and has no spare time (cost gap {stage['gap']:.0%}).",
            TEAL,
            "check",
        ),
    )
    slip = (
        (
            f"A four-week landing zone slip also does not fit ({reason.group(0)})."
            if reason
            else "A four-week landing zone slip also does not fit."
        )
        if not delay_fits
        else f"A four-week landing zone slip still fits with {delay.get('positions', '?')} positions."
    )
    deck.chip(MARGIN, 5.35, 5.98, 1.2, "warning", slip, bg=PURPLE, size=14)
    deck.chip(
        MARGIN + 6.15,
        5.35,
        5.98,
        1.2,
        "hourglass",
        "Only six and nine months were tested. A deadline in between needs another run.",
        bg=AMBER,
        size=14,
    )

    # Module 2: approach
    deck.divider(
        "Module 2",
        "Approach",
        "How the work is ordered and what it delivers",
        "flow",
        talk="Module two shows the order of work, the phases and the scope boundary.",
    )

    deck.new(
        "Execution method",
        "Migration starts only after design, platform, network and security checks",
        "Each box is a work item; testing runs alongside migration.",
        talk="Read left to right. Assessments and design come first, then the platform, then the checks that gate "
        "cutover, then migration and testing, then handover.",
        accent="only after",
    )
    columns = [
        ("Discover and design", ["WBS-001", "WBS-002", "WBS-003", "WBS-004", "WBS-010", "WBS-012", "WBS-014"], BLUE),
        ("Build the platform", ["WBS-005"], TEAL),
        ("Verify before cutover", ["WBS-011", "WBS-013"], PURPLE),
        ("Migrate and test", ["WBS-006", "WBS-007", "WBS-008", "WBS-015"], BLUE),
        ("Handover", ["WBS-016", "WBS-017", "WBS-009"], TEAL),
    ]
    col_w = 2.3
    deck.chevrons(MARGIN, 2.4, CONTENT_W, 0.6, [(head, colour) for head, _, colour in columns])
    for index, (_, ids, _) in enumerate(columns):
        x = MARGIN + index * (CONTENT_W / len(columns))
        for row, task_id in enumerate(i for i in ids if i in spec_tasks):
            item = deck.box(x + 0.05, 3.2 + row * 0.42, col_w, 0.36, fill=LIGHT, radius=0.12)
            deck.label(
                item,
                f"{task_id}  {profile.labels.get(task_id, spec_tasks[task_id].description)}",
                size=12,
                color=INK,
                bold=False,
            )
    deck.chip(
        MARGIN, 6.3, 5.98, 0.6, "flow", "Migration waits for assessments, platform, network and security", size=12
    )
    deck.chip(MARGIN + 6.15, 6.3, 5.98, 0.6, "flag", "Hypercare waits for migration, testing and handover", size=12)

    deck.new(
        "Scope to outcome",
        f"{len(phases)} phases, each ending in a named deliverable",
        "Acceptance wording is a demo placeholder.",
        talk="Each phase has a named deliverable. Acceptance wording is a placeholder for the owner to replace.",
        accent=f"{len(phases)} phases",
    )
    phase_icons = {
        "governance": "flag",
        "discovery": "target",
        "design": "document",
        "landing-zone": "cloud",
        "network-build": "network",
        "security-readiness": "shield",
        "migration": "server",
        "testing": "check",
        "transition": "people",
        "hypercare": "clock",
    }
    for index, phase in enumerate(phases):
        group = [t.spec for t in tasks if t.spec.phase == phase.id]
        x, y = MARGIN + (index % 3) * 4.1, 2.4 + (index // 3) * 1.5
        deck.box(x, y, 3.93, 1.38, fill=LIGHT, radius=0.06)
        deck.icon(
            phase_icons.get(phase.id, "document"),
            x + 0.2,
            y + 0.3,
            0.78,
            bg=PHASE_RAMP[index % len(PHASE_RAMP)],
            fg="FFFFFF",
        )
        deck.text(x + 1.15, y + 0.15, 2.7, 0.45, phase.name, size=15, bold=True, color=NAVY, font=HEAD)
        deck.text(
            x + 1.15,
            y + 0.62,
            2.7,
            0.7,
            clip("; ".join(dict.fromkeys(g.deliverable for g in group)), 52),
            size=12,
            color=GREY,
        )

    deck.new(
        "Scope boundary",
        "What is in scope, and what is not yet defined",
        "Gaps are stated, not filled in with guesses.",
        talk="The left column is what the estimate covers. The right column is what nobody has defined yet; none of it "
        "is priced or planned.",
        accent="not yet defined",
    )
    not_defined = [
        "Azure consumption pricing",
        "Travel, licences, taxes, discounts",
        "Customer responsibilities",
        "Security and data handling",
        "Third-party dependencies",
        "Change control",
    ]
    deck.checklist(MARGIN, 2.4, 5.98, 4.45, "In scope", "check", TEAL, [p.name for p in phases])
    deck.checklist(MARGIN + 6.15, 2.4, 5.98, 4.45, "Not yet defined", "warning", PURPLE, not_defined)

    # Module 3: plan and team
    deck.divider(
        "Module 3",
        "Plan and team",
        "When the work happens and who is needed",
        "people",
        talk="Module three covers the timeline, the weekly resource loading and the shape of the team.",
    )

    deck.new(
        "Delivery plan",
        f"The plan runs {last_week} weeks, with migration in weeks {min(cutover_weeks) + 1} to {max(cutover_weeks) + 1}",
        "Bars span the first to the last week in which a phase has planned work.",
        talk="Phases overlap because the scheduler minimises committed cost within the dependencies. Governance roles "
        "are committed every week.",
        accent=f"weeks {min(cutover_weeks) + 1} to {max(cutover_weeks) + 1}",
    )
    grid_x, grid_w, label_w = MARGIN + 2.5, CONTENT_W - 2.5, 2.5
    week_w = grid_w / count
    for period in range((count + 3) // 4):
        x0 = grid_x + period * 4 * week_w
        width = min(4, count - period * 4) * week_w
        header = deck.box(x0 + 0.01, 2.4, width - 0.02, 0.32, fill=NAVY, shape=MSO_SHAPE.RECTANGLE)
        deck.label(header, f"M{period + 1}", size=11)
    row_h = min(0.4, 3.9 / len(phases))
    for index, phase in enumerate(phases):
        y = 2.8 + index * row_h
        deck.box(
            MARGIN, y, CONTENT_W, row_h - 0.04, fill=LIGHT if index % 2 == 0 else "FFFFFF", shape=MSO_SHAPE.RECTANGLE
        )
        deck.text(
            MARGIN + 0.05,
            y,
            label_w,
            row_h - 0.04,
            phase.name,
            size=12,
            bold=True,
            color=NAVY,
            anchor=MSO_ANCHOR.MIDDLE,
        )
        weeks = [w for t in tasks if t.spec.phase == phase.id for w in worked.get(t.spec.id, ())]
        if weeks:
            bar = deck.box(
                grid_x + min(weeks) * week_w,
                y + 0.05,
                (max(weeks) - min(weeks) + 1) * week_w,
                row_h - 0.14,
                fill=PHASE_RAMP[index % len(PHASE_RAMP)],
            )
            narrow = (max(weeks) - min(weeks) + 1) * week_w < 1.0
            deck.label(
                bar,
                f"W{min(weeks) + 1}-{max(weeks) + 1}" if narrow else f"W{min(weeks) + 1}-W{max(weeks) + 1}",
                size=9 if narrow else 10,
                color="FFFFFF",
            )
            bar.text_frame.word_wrap = not narrow
    deck.chip(
        MARGIN,
        6.45,
        CONTENT_W,
        0.55,
        "people",
        "Project manager, delivery director and one Azure architect are committed every week",
        size=13,
    )

    deck.new(
        "Resource loading",
        f"{len(used)} whole-person positions are allocated across {count} weeks",
        "Binary weekly allocation: a position is committed for a continuous block or not at all.",
        talk=f"Each column is one week. The busiest week has {summary.peak_headcount} positions. People join once, "
        "stay for one continuous block and leave once.",
        accent=f"{len(used)} whole-person positions",
    )
    chart_data = CategoryChartData()
    chart_data.categories = [f"W{w + 1}" for w in range(count)]
    series_colours = [
        NAVY,
        TEAL,
        MINT,
        PURPLE,
        "FFA38A",
        AMBER,
        BLUE,
        "7C76AB",
        "6B7F9E",
        "9AA7BA",
        "2A446F",
        "C9D8EA",
        "D2D0CE",
    ]
    for role in role_order:
        members = [s for s in used if role_of[s.position_id] == role]
        chart_data.add_series(profile.roles[role].label, [sum(s.weeks[w] for s in members) for w in range(count)])
    frame = deck.slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_STACKED, Inches(MARGIN), Inches(2.3), Inches(CONTENT_W), Inches(4.1), chart_data
    )
    frame._element.nvGraphicFramePr.cNvPr.set("descr", "Stacked columns of allocated positions per week by role.")
    chart = frame.chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.legend.font.size = Pt(10)
    chart.plots[0].gap_width = 40
    for index, series in enumerate(chart.series):
        series.format.fill.solid()
        paint(series.format.fill.fore_color, series_colours[index % len(series_colours)])
    chart.category_axis.tick_labels.font.size = Pt(10)
    chart.value_axis.tick_labels.font.size = Pt(10)
    chart.value_axis.has_major_gridlines = True
    paint(chart.value_axis.major_gridlines.format.line.color, LINE)
    deck.text(
        MARGIN,
        6.5,
        CONTENT_W,
        0.4,
        [
            [
                (f"{person_weeks}", {"bold": True, "color": NAVY, "size": 14}),
                (" allocated person-weeks     ", {"color": GREY}),
                (f"{summary.peak_headcount}", {"bold": True, "color": NAVY, "size": 14}),
                (" positions in the busiest week     ", {"color": GREY}),
                (f"{len(used)}", {"bold": True, "color": NAVY, "size": 14}),
                (" positions used     ", {"color": GREY}),
                (f"{utilisation:.0%}", {"bold": True, "color": NAVY, "size": 14}),
                (" of allocated time is planned work", {"color": GREY}),
            ]
        ],
        size=11,
    )

    deck.new(
        "Team shape",
        "A small senior core with a wide delivery base",
        "Person-weeks by level; levels and service lines are made-up labels.",
        talk="The pyramid shows where the allocated person-weeks sit by level. About a quarter of the effort is onsite "
        "and the rest offshore. Location changes cost, not effort or schedule.",
        accent="small senior core",
    )
    level_pw = {lvl: 0 for lvl in ("SM", "M", "SA", "A")}
    for s in used:
        level_pw[profile.roles[role_of[s.position_id]].level] += sum(s.weeks)
    fills = [(NAVY, "FFFFFF"), (BLUE, "FFFFFF"), (TEAL, "FFFFFF"), (MINT, NAVY)]
    deck.layers(
        MARGIN,
        2.4,
        5.6,
        3.75,
        [
            (f"{lvl}   {pw} person-weeks", fill, ink)
            for (lvl, pw), (fill, ink) in zip(level_pw.items(), fills, strict=True)
        ],
    )
    donut = CategoryChartData()
    donut.categories = ["Onsite", "Offshore"]
    donut.add_series("Person-weeks", [onsite_pw, person_weeks - onsite_pw])
    frame = deck.slide.shapes.add_chart(
        XL_CHART_TYPE.DOUGHNUT, Inches(MARGIN + 6.4), Inches(2.3), Inches(5.3), Inches(3.9), donut
    )
    frame._element.nvGraphicFramePr.cNvPr.set("descr", "Onsite and offshore share of person-weeks.")
    frame.chart.has_title = False
    frame.chart.has_legend = True
    frame.chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    frame.chart.legend.include_in_layout = False
    frame.chart.legend.font.size = Pt(12)
    frame.chart.plots[0].has_data_labels = True
    frame.chart.plots[0].data_labels.show_percentage = True
    frame.chart.plots[0].data_labels.show_value = False
    frame.chart.plots[0].data_labels.font.size = Pt(14)
    frame.chart.plots[0].data_labels.font.bold = True
    frame.chart.plots[0].data_labels.font.color.rgb = RGBColor(255, 255, 255)
    for index, colour in enumerate((NAVY, TEAL)):
        point = frame.chart.plots[0].series[0].points[index]
        point.format.fill.solid()
        paint(point.format.fill.fore_color, colour)
    deck.chip(
        MARGIN,
        6.3,
        CONTENT_W,
        0.68,
        "gear",
        "Location comes from each role's day-rate table. It changes cost, not effort.",
        bg=NAVY,
        size=13,
    )

    deck.new(
        "Staffing reconciliation",
        "Allocated time versus planned work, by role",
        "People are whole and continuous, so allocated time can exceed planned work.",
        talk=f"{unused:.0f} person-weeks are allocated but not planned work. Most of it sits in the positions committed "
        "for the whole programme. Idle days stay visible and costed.",
        accent="Allocated time",
    )
    chart_data = CategoryChartData()
    chart_data.categories = [profile.roles[r].label for r in role_order]
    chart_data.add_series(
        "Allocated person-weeks", [sum(sum(s.weeks) for s in used if role_of[s.position_id] == r) for r in role_order]
    )
    chart_data.add_series(
        "Planned person-weeks",
        [
            round(sum(sum(s.work.values()) for s in used if role_of[s.position_id] == r) / full_week, 1)
            for r in role_order
        ],
    )
    frame = deck.slide.shapes.add_chart(
        XL_CHART_TYPE.BAR_CLUSTERED, Inches(MARGIN), Inches(2.3), Inches(8.3), Inches(4.6), chart_data
    )
    frame._element.nvGraphicFramePr.cNvPr.set("descr", "Allocated and planned person-weeks by role.")
    chart = frame.chart
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.legend.include_in_layout = False
    chart.legend.font.size = Pt(11)
    chart.plots[0].gap_width = 50
    chart.plots[0].has_data_labels = True
    chart.plots[0].data_labels.font.size = Pt(10)
    for series, colour in zip(chart.series, (MINT, TEAL), strict=True):
        series.format.fill.solid()
        paint(series.format.fill.fore_color, colour)
    chart.category_axis.reverse_order = True
    chart.category_axis.tick_labels.font.size = Pt(11)
    chart.value_axis.tick_labels.font.size = Pt(10)
    chart.value_axis.has_major_gridlines = False
    deck.tile(
        MARGIN + 8.6,
        2.4,
        3.53,
        1.95,
        "hourglass",
        f"{unused:.0f}",
        "idle person-weeks",
        f"{utilisation:.0%} of allocated time is planned work",
    )
    deck.chip(
        MARGIN + 8.6,
        4.55,
        3.53,
        1.0,
        "people",
        "Most idle time sits in the 3 positions committed throughout",
        bg=NAVY,
        size=12,
    )
    deck.chip(MARGIN + 8.6, 5.7, 3.53, 1.0, "check", "Idle days stay visible and costed", bg=TEAL, size=12)

    deck.new(
        "Resource loading",
        "Peak team size by role and four-week period",
        "Numbers are positions allocated in the busiest week of each period.",
        talk="Darker cells mean more people. The migration roles peak late, in the third quarter of the plan.",
        accent="Peak team size",
    )
    periods = (count + 3) // 4
    rows = [["Role (level / location)"] + [f"M{p + 1}" for p in range(periods)]]
    shades = {}
    for r_index, role in enumerate(role_order, start=1):
        members = [s for s in used if role_of[s.position_id] == role]
        item = profile.roles[role]
        row = [f"{item.label} ({item.level} / {locations[role]})"]
        for p in range(periods):
            peak = max(sum(s.weeks[w] for s in members) for w in range(p * 4, min(p * 4 + 4, count)))
            row.append(str(peak) if peak else "")
            shades[r_index, p + 1] = peak
        rows.append(row)
    table = deck.table(MARGIN, 2.3, CONTENT_W, rows, [4.2] + [1] * periods, row_h=0.31, size=10)
    top = max(shades.values())
    for (r, c), peak in shades.items():
        cell = table.cell(r, c)
        cell.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
        if peak:
            cell.fill.solid()
            cell.fill.fore_color.rgb = RGBColor.from_string(
                ["E3F0FA", "A8D4EC", "4DA3E0", "0078D4", "1F3353"][min(4, int(peak / top * 4.99))]
            )
            if peak / top > 0.5:
                cell.text_frame.paragraphs[0].runs[0].font.color.rgb = RGBColor(255, 255, 255)

    # Module 4: risks, options and decisions
    deck.divider(
        "Module 4",
        "Risks and decisions",
        "What could change the plan, and what to confirm",
        "shield",
        talk="Module four covers the what-if cases, the assumptions, the guardrails and the decisions needed.",
    )

    deck.new(
        "What-if cases",
        "Four what-if cases against the baseline",
        "Each case re-solves the schedule, except the rate case, which reprices the baseline.",
        talk="Four of five cases produce a plan. The late landing zone case does not fit. Plans are the best found, not "
        "proven cheapest, so differences mix real effects with search quality.",
        accent="Four what-if cases",
    )
    labels = {
        "baseline": "Baseline",
        "rate-increase": "Rates +5%",
        "productivity-reduction": "Productivity 0.70",
        "delay": "Landing zone 4 weeks late",
        "scope-increase": "Scope +10%",
    }
    shown = [key for key in labels if key in scenarios]
    for index, key in enumerate(shown):
        row = scenarios[key]
        fits = row.get("status") != "infeasible"
        x = MARGIN + index * 2.46
        deck.box(x, 2.4, 2.3, 3.05, fill=LIGHT, radius=0.06)
        deck.icon("check" if fits else "cross", x + 0.2, 2.6, 0.7, bg=TEAL if fits else RED)
        deck.text(x + 0.15, 3.4, 2.0, 0.65, labels[key], size=14, bold=True, color=NAVY)
        deck.text(
            x + 0.15,
            4.05,
            2.0,
            0.45,
            "Plan found" if fits else "Does not fit",
            size=17,
            bold=True,
            color=TEAL if fits else RED,
            font=HEAD,
        )
        if fits:
            deck.text(
                x + 0.15,
                4.55,
                2.0,
                0.8,
                [
                    f"{row['positions']} positions, peak {row['peak']}",
                    f"{row['committed_days']:,} committed days",
                    f"ends in week {row['last_week']}",
                ],
                size=12,
                color=GREY,
            )
    deck.banner(
        MARGIN, 5.75, CONTENT_W, 0.95, "warning", "Plans are the best found, not proven cheapest", colour=AMBER, size=16
    )

    deck.new(
        "Assumptions and change control",
        "The plan holds only while these assumptions hold",
        "Full list: RL workbook, Scope & Assumptions.",
        talk="Each card is an assumption. If one fails, the estimate must be re-run. The full list with consequences is "
        "on the Scope and Assumptions sheet of the RL workbook.",
        accent="only while",
    )
    topic_icons = {
        "Status": "flag",
        "Schedule": "calendar",
        "Productivity": "clock",
        "Staffing rules": "people",
        "Minimum assignment": "people",
        "Leave and holidays": "calendar",
        "Change freeze": "warning",
        "Complexity": "gear",
    }
    for index, (category, _, text, _consequence) in enumerate(sections["assumptions"][:8]):
        x, y = MARGIN + (index % 4) * 3.07, 2.4 + (index // 4) * 2.25
        deck.box(x, y, 2.93, 2.1, fill=LIGHT, radius=0.06)
        deck.icon(topic_icons.get(category, "document"), x + 0.15, y + 0.15, 0.55, bg=TEAL if index % 2 == 0 else NAVY)
        deck.text(
            x + 0.8, y + 0.15, 2.05, 0.55, category, size=14, bold=True, color=NAVY, font=HEAD, anchor=MSO_ANCHOR.MIDDLE
        )
        deck.text(x + 0.15, y + 0.85, 2.65, 1.2, clip(text, 52), size=12, color=INK)

    deck.new(
        "Guardrails",
        "Three guardrails protect the plan from shortcuts",
        "These hold however the numbers change.",
        talk="Staffing rules are never relaxed to lower an estimate. A separate validator rechecks every row without the "
        "solver. Nothing here is approved until the owner approves it.",
        accent="Three guardrails",
    )
    deck.header_card(
        MARGIN,
        2.45,
        3.93,
        3.9,
        "Whole-person staffing",
        "people",
        [
            "One row and ID per position",
            "No fractions: assigned or not",
            "One continuous block each",
            "Holidays change capacity, not continuity",
        ],
        band=TEAL,
    )
    deck.header_card(
        MARGIN + 4.1,
        2.45,
        3.93,
        3.9,
        "Independent checks",
        "check",
        [
            f"0 violations across {len(used)} positions",
            "RL workbook: 7 of 7 checks agree",
            f"{len(used)} positions unnamed: availability not checked",
        ],
        band=NAVY,
    )
    deck.header_card(
        MARGIN + 8.2,
        2.45,
        3.93,
        3.9,
        "Human approval",
        "shield",
        [
            "Nothing here is approved",
            "The owner approves any exception",
            f"Solver: {schedule.status.replace('-', ' ')}",
        ],
        band=PURPLE,
    )

    deck.new(
        "Executive decisions",
        "Five confirmations before any commitment",
        "None of these has been made. Nothing in this deck is an approval.",
        talk="Walk through the five confirmations. None has been made. The deadline and the plan quality are the two "
        "that change the cost most.",
        dark=True,
        accent="Five confirmations",
    )
    decisions = [
        ("Replace made-up inputs", "Quantities, hours per unit, rates and calendar need validated sources."),
        ("Define customer responsibilities", "Security, data handling, third-party dependencies and change control."),
        (
            "Confirm the staffing rules",
            "Whole people and one continuous block per position, with any exception approved.",
        ),
        ("Choose the deadline", "Six months does not fit. Nine months has no spare time."),
        ("Review the plan quality", "A cheaper plan may exist. Decide how much more search is worth."),
    ]
    for index, (head, sub) in enumerate(decisions):
        y = 2.4 + index * 0.85
        deck.box(MARGIN, y, CONTENT_W, 0.7, fill=PANEL)
        circle = deck.box(MARGIN + 0.15, y + 0.1, 0.5, 0.5, fill=PURPLE, shape=MSO_SHAPE.OVAL)
        deck.label(circle, f"{index + 1}", size=16)
        deck.text(
            MARGIN + 0.95,
            y + 0.08,
            4.3,
            0.5,
            head,
            size=17,
            bold=True,
            color="FFFFFF",
            anchor=MSO_ANCHOR.MIDDLE,
            font=HEAD,
        )
        deck.text(MARGIN + 5.4, y + 0.08, 6.5, 0.5, sub, size=13, color=SOFT, anchor=MSO_ANCHOR.MIDDLE)

    deck.new(
        "Next steps",
        "Five steps from this draft to a commitment",
        "Owners and dates are not set yet.",
        talk="These are the steps after a yes. Owners and dates are blank on purpose; the owner assigns them.",
        accent="Five steps",
    )
    deck.steps(
        MARGIN,
        2.5,
        CONTENT_W,
        [
            ("Validate inputs", "Replace made-up quantities, hours and rates"),
            ("Re-run", "Regenerate the estimate, RL and deck"),
            ("Add design", "Architecture and requirement traceability"),
            ("Review", "Owner reviews and approves"),
            ("Decide", "Commit only after approval"),
        ],
    )
    deck.banner(
        MARGIN,
        5.75,
        CONTENT_W,
        0.95,
        "flag",
        "Owners and dates are set by the owner, not assumed here",
        colour=NAVY,
        size=16,
    )

    deck.new(
        "Discussion",
        "Six questions for the discussion",
        "To settle the open decisions.",
        talk="Use these to open the conversation. They map to the five decisions.",
        accent="Six questions",
    )
    questions = [
        ("people", "Which roles must be onsite, and which can be offshore?"),
        ("database", "Which quantities can be validated first?"),
        ("calendar", "Is nine months acceptable, or should scope change?"),
        ("shield", "Who owns security and data handling?"),
        ("hourglass", "How much spare time is worth the extra cost?"),
        ("document", "What evidence is needed to approve the plan?"),
    ]
    for index, (kind, question) in enumerate(questions):
        deck.chip(
            MARGIN + (index % 2) * 6.15,
            2.45 + (index // 2) * 1.5,
            5.98,
            1.3,
            kind,
            question,
            bg=TEAL if index % 2 == 0 else NAVY,
            size=16,
        )

    # Appendix
    for part, chunk in enumerate((tasks[:9], tasks[9:]), start=1):
        deck.new(
            "Appendix",
            f"Work breakdown: hours, roles and order ({part} of 2)",
            "Hours are quantity times made-up hours per unit, with complexity applied once where it applies.",
            talk="Reference only.",
        )
        rows = [["ID", "Work item", "Role", "Hours", "Starts after", "Finishes no earlier than"]]
        for t in chunk:
            rows.append(
                [
                    t.spec.id,
                    t.spec.description,
                    profile.roles[t.spec.role].label,
                    f"{float(t.hours):,.0f}",
                    ", ".join(t.spec.depends_on),
                    ", ".join(t.spec.finish_after),
                ]
            )
        deck.table(MARGIN, 2.4, CONTENT_W, rows, [1.1, 4.0, 2.8, 0.9, 3.0, 2.2], row_h=0.4, size=10, align_right=(3,))

    deck.new(
        "Appendix",
        "Estimate basis: hours per unit and capacity",
        "All values are made up for the synthetic demo.",
        talk="Reference only.",
    )
    used_bm = {t.spec.benchmark for t in tasks}
    rows = [["Benchmark", "Unit", "Hours per unit", "Complexity applies"]]
    for b in a.benchmarks:
        if b.id in used_bm:
            rows.append([f"{b.id}  {b.activity}"[:46], b.unit, b.hours, "yes" if b.complexity_applies else "no"])
    deck.table(MARGIN, 2.25, 7.8, rows, [4.2, 1.2, 1.4, 1.4], row_h=0.25, size=9)
    deck.header_card(
        MARGIN + 8.1,
        2.3,
        4.03,
        3.2,
        "Capacity",
        "clock",
        [
            f"{a.calendar.paid_hours_per_day} paid hours a day",
            f"Productive time {a.calendar.productivity_factor} of that",
            f"Minimum {a.policy.minimum_assignment_working_days} committed working days per position",
        ],
        band=NAVY,
        size=13,
    )

    deck.new(
        "Appendix",
        "Provenance and status of this deck",
        "What produced these figures, and what has not been done.",
        talk="Reference only.",
    )
    rows = [
        ["Item", "Value"],
        ["Engagement", data.engagement_id],
        ["Canonical version", str(data.version)],
        ["Content SHA-256", data.content_sha256[:24] + "..."],
        ["Input files SHA-256", data.inputs_sha256[:24] + "..."],
        ["Schedule status", schedule.status],
        ["Human approvals recorded", "None for commercial, release or production use"],
        ["Independent review", "None: tested by the builder only"],
        ["Data", "Synthetic only; no customer data"],
    ]
    deck.table(MARGIN, 2.4, 8.6, rows, [2.6, 6], row_h=0.42, size=11, first_bold=True)
    deck.header_card(
        MARGIN + 8.9,
        2.4,
        3.23,
        2.9,
        "Not covered",
        "warning",
        ["Requirement traceability", "Architecture design", "Customer export", "Azure pricing"],
        band=AMBER,
        size=13,
    )

    deck.prs.save(str(path))
    return {"slides": deck.number}
