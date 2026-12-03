"""Deterministic layout checks for a built deck. Findings are returned, never silently fixed.

Checks: every shape lies inside the slide, text boxes do not overlap each other, no text is below the minimum size,
every slide has a title, and every icon group has alt text. Rendering and a human look are still required.
"""

import json
import re
import statistics
import zipfile
from pathlib import Path

from pptx import Presentation
from pptx.util import Emu

from engines.deck.theme import THEME_SLOTS

MIN_FONT_PT = 9
MAX_WORDS = 100  # per slide; numbers and symbols are not counted
MEDIAN_WORDS = 60  # across the deck: a ceiling that must only ever be lowered
MIN_CONTRAST = 4.5  # WCAG AA for normal text
MAX_OVAL_IN = 3.2  # a larger free oval is decoration unless it is named "backdrop..."
TOLERANCE = Emu(54864)  # 0.06 inch: frame padding, not visible overlap


def _box(shape):
    return shape.left, shape.top, shape.left + shape.width, shape.top + shape.height


def _overlap(a, b) -> bool:
    return a[0] < b[2] - TOLERANCE and b[0] < a[2] - TOLERANCE and a[1] < b[3] - TOLERANCE and b[1] < a[3] - TOLERANCE


def check_deck(path) -> list[str]:
    """Return one finding string per problem; an empty list means every check passed."""
    prs = Presentation(str(path))
    width, height = prs.slide_width, prs.slide_height
    findings: list[str] = []
    for number, slide in enumerate(prs.slides, start=1):
        title = slide.shapes.title
        if title is None or not title.text_frame.text.strip():
            findings.append(f"slide {number}: no title")
        texts = []
        for shape in slide.shapes:
            if shape.left is None:
                continue
            left, top, right, bottom = _box(shape)
            if left < -TOLERANCE or top < -TOLERANCE or right > width + TOLERANCE or bottom > height + TOLERANCE:
                findings.append(f"slide {number}: '{shape.name}' extends outside the slide")
            if shape.shape_type == 6 and not shape._element.nvGrpSpPr.cNvPr.get("descr"):
                findings.append(f"slide {number}: group '{shape.name}' has no alt text")
            if shape.shape_type == 1 and shape.auto_shape_type in (51, 52):  # chevrons overlap by design
                continue
            if shape.has_text_frame and shape.text_frame.text.strip():
                texts.append(shape)
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        if run.font.size is not None and run.font.size.pt < MIN_FONT_PT and run.text.strip():
                            findings.append(f"slide {number}: text below {MIN_FONT_PT}pt in '{shape.name}'")
        for index, first in enumerate(texts):
            for second in texts[index + 1 :]:
                if _overlap(_box(first), _box(second)):
                    findings.append(f"slide {number}: text '{first.name}' overlaps '{second.name}'")
    return findings


def _words(shapes) -> int:
    total = 0
    for shape in shapes:
        if shape.shape_type == 6:
            total += _words(shape.shapes)
        elif shape.has_text_frame:
            total += sum(1 for token in shape.text_frame.text.split() if re.search(r"[A-Za-z]", token))
    return total


def word_counts(path) -> list[int]:
    return [_words(slide.shapes) for slide in Presentation(str(path)).slides]


def _luminance(code: str) -> float:
    channels = [int(code[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(first: str, second: str) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


_SCHEME = {
    "TEXT_2": "dk2",
    "BACKGROUND_2": "lt2",
    "ACCENT_1": "accent1",
    "ACCENT_2": "accent2",
    "ACCENT_3": "accent3",
    "ACCENT_4": "accent4",
    "ACCENT_5": "accent5",
    "ACCENT_6": "accent6",
    "BACKGROUND_1": None,
    "TEXT_1": None,
}


def _resolve(color) -> str | None:
    """Hex of a colour format, or None when it cannot be resolved (inherited or unknown)."""
    try:
        if color.type is None:
            return None
        if color.type == 1:
            return str(color.rgb)
        name = str(color.theme_color).split(".")[-1].split(" ")[0]
        if name in ("BACKGROUND_1",):
            return "FFFFFF"
        return THEME_SLOTS.get(_SCHEME.get(name) or "")
    except (AttributeError, ValueError, KeyError):
        return None


def check_quality(path) -> list[str]:
    """Words per slide, the deck median, text contrast against its own fill, and oversized free ovals."""
    prs = Presentation(str(path))
    findings: list[str] = []
    counts = word_counts(path)
    for number, count in enumerate(counts, start=1):
        if count > MAX_WORDS:
            findings.append(f"slide {number}: {count} words, budget is {MAX_WORDS}")
    if counts and statistics.median(counts) > MEDIAN_WORDS:
        findings.append(f"deck median is {statistics.median(counts)} words, ceiling is {MEDIAN_WORDS}")
    for number, slide in enumerate(prs.slides, start=1):
        for shape in slide.shapes:
            if (
                shape.shape_type == 1
                and shape.auto_shape_type == 9
                and shape.width > Emu(int(MAX_OVAL_IN * 914400))
                and not shape.name.lower().startswith("backdrop")
            ):
                findings.append(
                    f"slide {number}: oval '{shape.name}' is {shape.width / 914400:.1f}in wide, "
                    "free-floating decoration"
                )
            if shape.shape_type != 1 or not shape.has_text_frame or not shape.text_frame.text.strip():
                continue
            try:
                fill = _resolve(shape.fill.fore_color) if shape.fill.type == 1 else None
            except (AttributeError, TypeError):
                fill = None
            if fill is None:
                continue
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    ink = _resolve(run.font.color) if run.text.strip() else None
                    if ink and contrast(ink, fill) < MIN_CONTRAST:
                        findings.append(
                            f"slide {number}: '{run.text[:24]}' contrast {contrast(ink, fill):.1f}:1 on '{shape.name}'"
                        )
    return findings


PROFILE = json.loads((Path(__file__).with_name("style_profile.json")).read_text(encoding="utf-8"))


def check_style(path) -> list[str]:
    """Colours, fonts and theme must match the reference style profile. Every deck, every time."""
    allowed_colours = {value.upper() for value in PROFILE["palette"].values() if isinstance(value, str)}
    allowed_colours |= {value.upper() for value in PROFILE["palette"]["extra"]}
    allowed_fonts = set(PROFILE["fonts"]["allowed"]) | {"", "+mj-lt", "+mn-lt", "+mj-ea", "+mn-ea", "+mj-cs", "+mn-cs"}
    findings: list[str] = []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            if not name.endswith(".xml"):
                continue
            xml = archive.read(name).decode("utf-8", "ignore")
            if name == "ppt/theme/theme1.xml":
                for slot, code in PROFILE["theme"].items():
                    match = re.search(rf"<a:{slot}>.*?val=\"([0-9A-Fa-f]{{6}})\"", xml, re.S)
                    if not match or match.group(1).upper() != code.upper():
                        found = match.group(1) if match else "missing"
                        findings.append(f"theme {slot} is {found}, profile says {code}")
                for tag, key in (("majorFont", "heading"), ("minorFont", "body")):
                    match = re.search(rf"<a:{tag}>\s*<a:latin typeface=\"([^\"]*)\"", xml)
                    if not match or match.group(1) != PROFILE["fonts"][key]:
                        findings.append(
                            f"theme {tag} is {match.group(1) if match else 'missing'}, "
                            f"profile says {PROFILE['fonts'][key]}"
                        )
            elif name.startswith(("ppt/slides/", "ppt/slideLayouts/", "ppt/slideMasters/", "ppt/charts/")):
                for code in sorted(set(re.findall(r'srgbClr val="([0-9A-Fa-f]{6})"', xml))):
                    if code.upper() not in allowed_colours:
                        findings.append(f"{name}: colour {code.upper()} is not in the reference palette")
                for face in sorted(set(re.findall(r'<a:(?:latin|ea|cs) typeface="([^"]*)"', xml))):
                    if face not in allowed_fonts:
                        findings.append(f"{name}: font '{face}' is not in the reference type set")
    return findings


def check_all(path) -> list[str]:
    return check_deck(path) + check_quality(path) + check_style(path)
