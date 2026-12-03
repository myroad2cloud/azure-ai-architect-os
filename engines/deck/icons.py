"""Editable icons for the solution deck, drawn from native PowerPoint shapes.

Each icon is one group of ordinary shapes (circle, rectangles, freeform polygons), so it can be recoloured, resized
or ungrouped in PowerPoint. No pictures and no external icon files are used.
"""

from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Inches, Pt

from engines.deck.theme import paint

ICON_KINDS = (
    "person",
    "people",
    "calendar",
    "bars",
    "server",
    "window",
    "database",
    "cloud",
    "shield",
    "network",
    "check",
    "cross",
    "warning",
    "gear",
    "document",
    "clock",
    "target",
    "flag",
    "hourglass",
    "flow",
)


def _fill(shape, colour):
    shape.shadow.inherit = False
    shape.fill.solid()
    paint(shape.fill.fore_color, colour)
    shape.line.fill.background()
    return shape


def draw_icon(slide, kind, x, y, d, bg, fg="FFFFFF", name=None):
    """Draw one icon with its top-left corner at (x, y) inches and a diameter of d inches."""
    if kind not in ICON_KINDS:
        raise ValueError(f"unknown icon {kind!r}")
    parts = []

    def shape(auto, u, v, w, h, colour=fg):
        item = slide.shapes.add_shape(auto, Inches(x + d * u), Inches(y + d * v), Inches(d * w), Inches(d * h))
        parts.append(_fill(item, colour))
        return item

    def poly(points, colour=fg):
        pts = [(Inches(x + d * u), Inches(y + d * v)) for u, v in points]
        builder = slide.shapes.build_freeform(pts[0][0], pts[0][1])
        builder.add_line_segments(pts[1:], close=True)
        parts.append(_fill(builder.convert_to_shape(), colour))

    def line(u1, v1, u2, v2, weight=1.6):
        item = slide.shapes.add_connector(
            MSO_CONNECTOR.STRAIGHT, Inches(x + d * u1), Inches(y + d * v1), Inches(x + d * u2), Inches(y + d * v2)
        )
        paint(item.line.color, fg)
        item.line.width = Pt(weight * max(d, 0.4) / 0.6)
        parts.append(item)

    def person(u, v, k):
        shape(MSO_SHAPE.OVAL, u + 0.09 * k, v, 0.16 * k, 0.16 * k)
        shape(MSO_SHAPE.ROUND_2_SAME_RECTANGLE, u, v + 0.19 * k, 0.34 * k, 0.24 * k)

    shape(MSO_SHAPE.OVAL, 0, 0, 1, 1, bg)
    rect, round_rect, oval = MSO_SHAPE.RECTANGLE, MSO_SHAPE.ROUNDED_RECTANGLE, MSO_SHAPE.OVAL
    if kind == "person":
        person(0.33, 0.27, 1.0)
    elif kind == "people":
        person(0.2, 0.33, 0.8)
        person(0.5, 0.33, 0.8)
        person(0.35, 0.24, 1.0)
    elif kind == "calendar":
        shape(round_rect, 0.27, 0.32, 0.46, 0.4)
        shape(rect, 0.35, 0.25, 0.05, 0.12)
        shape(rect, 0.6, 0.25, 0.05, 0.12)
        shape(rect, 0.27, 0.43, 0.46, 0.03, bg)
        for column in range(3):
            for row in range(2):
                shape(rect, 0.33 + column * 0.13, 0.5 + row * 0.1, 0.08, 0.06, bg)
    elif kind == "bars":
        for index, height in enumerate((0.16, 0.28, 0.4)):
            shape(rect, 0.29 + index * 0.15, 0.72 - height, 0.1, height)
    elif kind == "server":
        for row in range(2):
            shape(round_rect, 0.26, 0.28 + row * 0.24, 0.48, 0.19)
            shape(oval, 0.31, 0.345 + row * 0.24, 0.05, 0.05, bg)
            shape(rect, 0.45, 0.35 + row * 0.24, 0.22, 0.03, bg)
    elif kind == "window":
        shape(round_rect, 0.26, 0.29, 0.48, 0.42)
        shape(rect, 0.3, 0.42, 0.4, 0.25, bg)
        for dot in range(3):
            shape(oval, 0.31 + dot * 0.06, 0.33, 0.04, 0.04, bg)
    elif kind == "database":
        shape(MSO_SHAPE.CAN, 0.3, 0.25, 0.4, 0.5)
    elif kind == "cloud":
        shape(MSO_SHAPE.CLOUD, 0.23, 0.3, 0.54, 0.4)
    elif kind == "shield":
        poly([(0.5, 0.24), (0.73, 0.32), (0.73, 0.52), (0.5, 0.77), (0.27, 0.52), (0.27, 0.32)])
        poly([(0.5, 0.33), (0.64, 0.38), (0.64, 0.51), (0.5, 0.66)], bg)
    elif kind == "network":
        line(0.5, 0.33, 0.33, 0.66)
        line(0.5, 0.33, 0.67, 0.66)
        line(0.33, 0.66, 0.67, 0.66)
        for u, v in ((0.44, 0.24), (0.27, 0.6), (0.61, 0.6)):
            shape(oval, u, v, 0.12, 0.12)
    elif kind == "check":
        poly([(0.27, 0.51), (0.34, 0.44), (0.44, 0.54), (0.66, 0.31), (0.73, 0.38), (0.44, 0.68)])
    elif kind == "cross":
        shape(MSO_SHAPE.MATH_MULTIPLY, 0.25, 0.25, 0.5, 0.5)
    elif kind == "warning":
        shape(MSO_SHAPE.ISOSCELES_TRIANGLE, 0.25, 0.26, 0.5, 0.46)
        shape(rect, 0.485, 0.4, 0.03, 0.16, bg)
        shape(oval, 0.48, 0.6, 0.04, 0.04, bg)
    elif kind == "gear":
        shape(MSO_SHAPE.GEAR_6, 0.25, 0.25, 0.5, 0.5)
        shape(oval, 0.42, 0.42, 0.16, 0.16, bg)
    elif kind == "document":
        shape(MSO_SHAPE.FLOWCHART_DOCUMENT, 0.31, 0.26, 0.38, 0.48)
        for row in range(3):
            shape(rect, 0.36, 0.36 + row * 0.09, 0.28, 0.025, bg)
    elif kind == "clock":
        shape(oval, 0.25, 0.25, 0.5, 0.5)
        shape(oval, 0.3, 0.3, 0.4, 0.4, bg)
        shape(rect, 0.49, 0.35, 0.025, 0.16)
        shape(rect, 0.49, 0.49, 0.13, 0.025)
    elif kind == "target":
        shape(oval, 0.25, 0.25, 0.5, 0.5)
        shape(oval, 0.31, 0.31, 0.38, 0.38, bg)
        shape(oval, 0.38, 0.38, 0.24, 0.24)
        shape(oval, 0.45, 0.45, 0.1, 0.1, bg)
    elif kind == "flag":
        shape(rect, 0.31, 0.25, 0.035, 0.5)
        poly([(0.345, 0.27), (0.7, 0.27), (0.6, 0.39), (0.7, 0.51), (0.345, 0.51)])
    elif kind == "hourglass":
        shape(MSO_SHAPE.FLOWCHART_COLLATE, 0.33, 0.26, 0.34, 0.48)
    elif kind == "flow":
        shape(MSO_SHAPE.CHEVRON, 0.24, 0.35, 0.28, 0.3)
        shape(MSO_SHAPE.CHEVRON, 0.46, 0.35, 0.28, 0.3)
    group = slide.shapes.add_group_shape(shapes=parts)
    group.name = name or f"icon-{kind}"
    group._element.nvGrpSpPr.cNvPr.set("descr", f"{kind} icon")
    return group
