"""Theme, master and layouts for the solution deck.

Colours and fonts live in the presentation theme, and shapes point at theme colours, so one edit in PowerPoint
(Design > Variants > Colors) restyles the whole deck. Layouts carry the title placeholder, footer and slide number.
"""

import re

from pptx.dml.color import RGBColor
from pptx.enum.dml import MSO_THEME_COLOR
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml import parse_xml
from pptx.util import Inches

# Palette from the owner's Microsoft partner reference decks (Frontier Firm Light and Azure 2023 themes): navy 1F3353,
# Microsoft blue 0078D4, light blue A8D4EC, neutral F4F3F5, ink 323139, Segoe UI. Coral is darkened from F87483
# so white text on it reaches 4.5:1. The tokens are recorded in engines/deck/style_profile.json.
NAVY, TEAL, BLUE, PURPLE = "1F3353", "0078D4", "6264A7", "D13F55"
INK, GREY, LIGHT, LINE = "323139", "505050", "F4F3F5", "D2D0CE"
GREEN, RED, AMBER = "1E9E6A", "C0392B", "E9A23B"
PANEL, MINT = "2A446F", "A8D4EC"
SOFT, FOOT_DARK = "C9D8EA", "A9B9D0"
FONT, HEAD = "Segoe UI", "Segoe UI Semibold"
WIDTH, HEIGHT = 13.333, 7.5
MARGIN = 0.6
CONTENT_W = WIDTH - 2 * MARGIN
FOOTER = "Synthetic demo | internal draft | made-up values, not a commercial approval"

THEME_SLOTS = {
    "dk2": NAVY,
    "lt2": LIGHT,
    "accent1": TEAL,
    "accent2": PURPLE,
    "accent3": BLUE,
    "accent4": AMBER,
    "accent5": MINT,
    "accent6": NAVY,
    "hlink": TEAL,
    "folHlink": GREY,
}
THEME_MAP = {
    TEAL: MSO_THEME_COLOR.ACCENT_1,
    PURPLE: MSO_THEME_COLOR.ACCENT_2,
    BLUE: MSO_THEME_COLOR.ACCENT_3,
    AMBER: MSO_THEME_COLOR.ACCENT_4,
    MINT: MSO_THEME_COLOR.ACCENT_5,
    NAVY: MSO_THEME_COLOR.TEXT_2,
    LIGHT: MSO_THEME_COLOR.BACKGROUND_2,
}
NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}
NSDECL = " ".join(f'xmlns:{k}="{v}"' for k, v in NS.items())


def paint(color_format, code: str) -> None:
    """Colour from the theme when the code is a theme colour, otherwise an explicit RGB value."""
    theme = THEME_MAP.get(code)
    if theme is not None:
        color_format.theme_color = theme
    else:
        color_format.rgb = RGBColor.from_string(code)


def _apply_theme(prs) -> None:
    part = prs.slide_master.part.part_related_by(RT.THEME)
    xml = part.blob.decode("utf-8")
    for slot, code in THEME_SLOTS.items():
        xml = re.sub(rf"(<a:{slot}>).*?(</a:{slot}>)", rf'\1<a:srgbClr val="{code}"/>\2', xml, flags=re.S)
    xml = re.sub(r'(<a:majorFont>\s*<a:latin typeface=")[^"]*(")', rf"\g<1>{HEAD}\2", xml)
    xml = re.sub(r'(<a:minorFont>\s*<a:latin typeface=")[^"]*(")', rf"\g<1>{FONT}\2", xml)
    xml = re.sub(r'(<a:theme [^>]*name=")[^"]*(")', r"\g<1>Azure AI Architect OS\2", xml, count=1)
    part._blob = xml.encode("utf-8")


def _style_placeholder(placeholder, x, y, w, h, size, colour, bold=True, major=True, anchor="t") -> None:
    placeholder.left, placeholder.top, placeholder.width, placeholder.height = (
        Inches(x),
        Inches(y),
        Inches(w),
        Inches(h),
    )
    body = placeholder._element.txBody
    body_pr = body.find("a:bodyPr", NS)
    for key in list(body_pr.attrib):
        del body_pr.attrib[key]
    body_pr.set("anchor", anchor)
    body_pr.set("wrap", "square")
    for child in list(body_pr):
        body_pr.remove(child)
    fill = f'<a:schemeClr val="{colour}"/>' if len(colour) <= 4 else f'<a:srgbClr val="{colour}"/>'
    face = "+mj-lt" if major else "+mn-lt"
    lst = parse_xml(
        f'<a:lstStyle {NSDECL}><a:lvl1pPr marL="0" indent="0" algn="l"><a:lnSpc><a:spcPct val="95000"/></a:lnSpc>'
        f'<a:spcBef><a:spcPts val="0"/></a:spcBef><a:buNone/><a:defRPr sz="{int(size * 100)}" b="{int(bold)}">'
        f'<a:solidFill>{fill}</a:solidFill><a:latin typeface="{face}"/></a:defRPr></a:lvl1pPr></a:lstStyle>'
    )
    old = body.find("a:lstStyle", NS)
    if old is not None:
        body.remove(old)
    body.insert(list(body).index(body_pr) + 1, lst)


def _layout_text(layout, ident, x, y, w, h, content, colour, align="l", field=False) -> None:
    run = (
        (
            '<a:fld id="{B6F15528-21DE-4FAA-801E-634DDDAF4B2B}" type="slidenum">'
            f'<a:rPr lang="en-GB" sz="1000"><a:solidFill><a:srgbClr val="{colour}"/></a:solidFill></a:rPr>'
            "<a:t>&lt;#&gt;</a:t></a:fld>"
        )
        if field
        else (
            f'<a:r><a:rPr lang="en-GB" sz="1000"><a:solidFill><a:srgbClr val="{colour}"/></a:solidFill>'
            f'<a:latin typeface="+mn-lt"/></a:rPr><a:t>{content}</a:t></a:r>'
        )
    )
    shape = parse_xml(
        f'<p:sp {NSDECL}><p:nvSpPr><p:cNvPr id="{ident}" name="{"Slide number" if field else "Footer note"}"/>'
        '<p:cNvSpPr txBox="1"/><p:nvPr userDrawn="1"/></p:nvSpPr><p:spPr><a:xfrm>'
        f'<a:off x="{Inches(x)}" y="{Inches(y)}"/><a:ext cx="{Inches(w)}" cy="{Inches(h)}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody>'
        '<a:bodyPr wrap="square" lIns="36576" rIns="36576" tIns="18288" bIns="18288"/><a:lstStyle/>'
        f'<a:p><a:pPr algn="{align}"/>{run}</a:p></p:txBody></p:sp>'
    )
    layout.shapes._spTree.append(shape)


def _background(layout, code) -> None:
    layout.background.fill.solid()
    paint(layout.background.fill.fore_color, code)


def _drop_placeholders(layout, keep: set[str]) -> None:
    for placeholder in list(layout.placeholders):
        kind = str(placeholder.placeholder_format.type)
        if not any(token in kind for token in keep):
            placeholder._element.getparent().remove(placeholder._element)


def prepare_template(prs, footer: str = FOOTER) -> dict:
    """Restyle the default template: theme, a small set of named layouts, footer and slide number."""
    prs.slide_width, prs.slide_height = Inches(WIDTH), Inches(HEIGHT)
    _apply_theme(prs)
    layouts = {layout.name: layout for layout in prs.slide_layouts}
    keep = {
        "Title Slide": "Cover",
        "Section Header": "Divider",
        "Title Only": "Content",
        "Title and Content": "Dark content",
    }
    for layout in list(prs.slide_layouts):
        if layout.name not in keep and layout.name != "Blank":
            prs.slide_layouts.remove(layout)
    for old, new in keep.items():
        layouts[old]._element.cSld.set("name", new)
    named = {layout.name: layout for layout in prs.slide_layouts}

    cover = named["Cover"]
    _background(cover, NAVY)
    _drop_placeholders(cover, {"TITLE", "SUBTITLE"})
    _style_placeholder(cover.placeholders[0], MARGIN, 1.9, 7.4, 2.6, 44, "bg1")
    _style_placeholder(cover.placeholders[1], MARGIN, 4.6, 7.0, 1.0, 18, SOFT, bold=False, major=False)

    divider = named["Divider"]
    _background(divider, NAVY)
    _drop_placeholders(divider, {"TITLE", "BODY"})
    _style_placeholder(divider.placeholders[0], MARGIN, 2.5, 8.2, 1.5, 44, "bg1")
    _style_placeholder(divider.placeholders[1], MARGIN, 4.1, 8.2, 0.9, 18, SOFT, bold=False, major=False)

    content = named["Content"]
    _drop_placeholders(content, {"TITLE"})
    _style_placeholder(content.placeholders[0], MARGIN, 0.65, CONTENT_W, 1.15, 30, "tx2")
    dark = named["Dark content"]
    _background(dark, NAVY)
    _drop_placeholders(dark, {"TITLE"})
    _style_placeholder(dark.placeholders[0], MARGIN, 0.65, CONTENT_W, 1.15, 30, "bg1")

    for layout, colour in ((content, GREY), (dark, FOOT_DARK)):
        _layout_text(layout, 901, MARGIN, 7.05, 9, 0.3, footer, colour)
        _layout_text(layout, 902, WIDTH - MARGIN - 1.0, 7.05, 1.0, 0.3, "", colour, align="r", field=True)
    return named
