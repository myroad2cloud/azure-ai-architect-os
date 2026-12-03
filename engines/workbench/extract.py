"""Text extraction with provenance. Documents are parsed as data: nothing is executed or followed.

Each unit carries a locator a reviewer can open: a chat message, a PDF page, a Word heading and table row, an Excel
sheet and range, a CSV row, a PowerPoint slide, or a line range. A failing file returns a status, never an exception,
so the other files in the same submission stay usable.
"""

import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

ALLOWED_TYPES = {"txt", "md", "docx", "pdf", "xlsx", "csv", "pptx"}
MAX_UNITS = 20000
MAX_UNIT_CHARS = 2000
MIN_PDF_CHARS = 20


@dataclass
class Unit:
    locator: str
    text: str


@dataclass
class Extraction:
    status: str  # ok, empty, needs-ocr, failed
    units: list[Unit] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    capability: str = "text-extraction"


def _clip(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()[:MAX_UNIT_CHARS]


def _finish(units: list[Unit], notes: list[str]) -> Extraction:
    units = [u for u in units if u.text]
    if len(units) > MAX_UNITS:
        notes.append(f"only the first {MAX_UNITS} text units were read")
        units = units[:MAX_UNITS]
    return Extraction("ok" if units else "empty", units, notes)


def _text(data: bytes, ext: str) -> Extraction:
    lines = data.decode("utf-8", errors="replace").splitlines()
    units, heading, start, block = [], "", 1, []

    def flush(end: int) -> None:
        if block:
            where = f"heading '{heading}', lines {start}-{end}" if heading else f"lines {start}-{end}"
            units.append(Unit(where, _clip(" ".join(block))))
            block.clear()

    for number, line in enumerate(lines, start=1):
        if ext == "md" and line.startswith("#"):
            flush(number - 1)
            heading, start = line.lstrip("# ").strip()[:80], number + 1
        elif not line.strip():
            flush(number - 1)
            start = number + 1
        else:
            if not block:
                start = number
            block.append(line.strip())
    flush(len(lines))
    return _finish(units, [])


def _csv(data: bytes) -> Extraction:
    rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig", errors="replace"))))
    if not rows:
        return Extraction("empty")
    header, units = rows[0], []
    for number, row in enumerate(rows[1:], start=2):
        pairs = [f"{h.strip()}={v.strip()}" for h, v in zip(header, row, strict=False) if v.strip()]
        units.append(Unit(f"CSV row {number}", _clip("; ".join(pairs))))
    return _finish(units, [f"columns: {', '.join(h.strip() for h in header)}"])


def _xlsx(path: Path) -> Extraction:
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter

    # data_only reads stored values, so no formula is evaluated; keep_links stays off so no external link is followed.
    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    units, notes = [], []
    for sheet in book.worksheets:
        if sheet.sheet_state != "visible":
            notes.append(f"hidden sheet '{sheet.title}' was skipped")
            continue
        header: list[str] = []
        for number, row in enumerate(sheet.iter_rows(values_only=True), start=1):
            cells = ["" if v is None else str(v).strip() for v in row]
            if not any(cells):
                continue
            last = get_column_letter(max(i for i, c in enumerate(cells, start=1) if c))
            if not header:
                header = cells
                units.append(
                    Unit(
                        f"sheet '{sheet.title}'!A{number}:{last}{number} (header)",
                        _clip("; ".join(c for c in cells if c)),
                    )
                )
                continue
            pairs = [f"{h}={v}" if h else v for h, v in zip(header, cells, strict=False) if v]
            units.append(Unit(f"sheet '{sheet.title}'!A{number}:{last}{number}", _clip("; ".join(pairs))))
            if len(units) > MAX_UNITS:
                break
    book.close()
    return _finish(units, notes)


def _docx(path: Path) -> Extraction:
    from docx import Document

    document = Document(str(path))
    units, heading, para, tables = [], "", 0, 0
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            from docx.text.paragraph import Paragraph

            paragraph = Paragraph(child, document)
            text = _clip(paragraph.text)
            if not text:
                continue
            if paragraph.style is not None and paragraph.style.name.lower().startswith(("heading", "title")):
                heading, para = text[:80], 0
                continue
            para += 1
            where = f"heading '{heading}', paragraph {para}" if heading else f"paragraph {para}"
            units.append(Unit(where, text))
        elif tag == "tbl":
            from docx.table import Table

            tables += 1
            table = Table(child, document)
            for r, row in enumerate(table.rows, start=1):
                texts = [_clip(c.text) for c in row.cells]
                units.append(
                    Unit(
                        f"heading '{heading}', table {tables}, row {r}" if heading else f"table {tables}, row {r}",
                        _clip("; ".join(t for t in texts if t)),
                    )
                )
    return _finish(units, [])


def _pdf(path: Path) -> Extraction:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        return Extraction("failed", notes=["the PDF is encrypted; no password was tried"])
    units, total = [], 0
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        total += len(text.strip())
        for k, block in enumerate(re.split(r"\n\s*\n", text), start=1):
            cleaned = _clip(block)
            if cleaned:
                units.append(Unit(f"page {number}, block {k}", cleaned))
    if total < MIN_PDF_CHARS:
        return Extraction(
            "needs-ocr",
            notes=[
                "no searchable text: this looks like a scanned or image-only PDF. OCR is needed and is not built yet"
            ],
        )
    return _finish(units, [])


def _pptx(path: Path) -> Extraction:
    from pptx import Presentation

    units = []
    for number, slide in enumerate(Presentation(str(path)).slides, start=1):
        for shape in slide.shapes:
            if shape.has_text_frame and shape.text_frame.text.strip():
                units.append(Unit(f"slide {number}", _clip(shape.text_frame.text)))
            if getattr(shape, "has_table", False) and shape.has_table:
                for r, row in enumerate(shape.table.rows, start=1):
                    units.append(Unit(f"slide {number}, table row {r}", _clip("; ".join(c.text for c in row.cells))))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            units.append(Unit(f"slide {number} notes", _clip(slide.notes_slide.notes_text_frame.text)))
    return _finish(units, [])


def extract_file(path: Path, ext: str) -> Extraction:
    try:
        if ext in ("txt", "md"):
            return _text(path.read_bytes(), ext)
        if ext == "csv":
            return _csv(path.read_bytes())
        return {"xlsx": _xlsx, "docx": _docx, "pdf": _pdf, "pptx": _pptx}[ext](path)
    except Exception as error:
        return Extraction("failed", notes=[f"could not read the file: {type(error).__name__}"])


def extract_chat(text: str, message_id: str) -> Extraction:
    units = []
    for k, block in enumerate(re.split(r"\n\s*\n", text.strip()), start=1):
        cleaned = _clip(block)
        if cleaned:
            units.append(Unit(f"chat message {message_id}, paragraph {k}", cleaned))
    return _finish(units, [])
