"""The deck guard must catch the mistakes it exists for: off-slide shapes, off-palette colours, off-profile fonts."""

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches

from engines.deck.checks import PROFILE, check_deck, check_quality, check_style, contrast


def _deck(tmp_path, mutate):
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    mutate(slide)
    path = tmp_path / "deck.pptx"
    prs.save(path)
    return path


def test_shape_outside_slide_is_found(tmp_path):
    path = _deck(tmp_path, lambda s: s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(10), Inches(-2), Inches(7), Inches(7)))
    assert any("outside the slide" in f for f in check_deck(path))
    assert any("free-floating decoration" in f for f in check_quality(path))


def test_off_palette_colour_and_font_are_found(tmp_path):
    def mutate(slide):
        box = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1), Inches(1), Inches(2), Inches(1))
        box.fill.solid()
        box.fill.fore_color.rgb = RGBColor.from_string("12AB34")
        box.text_frame.text = "text"
        box.text_frame.paragraphs[0].runs[0].font.name = "Comic Sans MS"

    findings = check_style(_deck(tmp_path, mutate))
    assert any("12AB34" in f for f in findings)
    assert any("Comic Sans MS" in f for f in findings)


def test_profile_holds_tokens_only_and_contrast_is_sound():
    assert set(PROFILE) >= {"fonts", "theme", "palette", "type_scale_pt"}
    assert contrast("FFFFFF", PROFILE["palette"]["primary"]) >= 4.5
    assert contrast("FFFFFF", PROFILE["palette"]["accent"]) >= 4.5
