import pymupdf
import pytest

from aurora_exam_splitter.core.name_zone import MARGIN_X, MARGIN_Y, NameZone
from aurora_exam_splitter.core.pdf_source import PdfSource


def test_parse_valid_zone():
    assert NameZone.parse("0.4,0.6,0.95,0.85") == NameZone(0.4, 0.6, 0.95, 0.85)


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "0.1,0.2,0.3",  # three values
        "a,b,c,d",  # not numeric
        "-0.1,0.2,0.5,0.6",  # out of range
        "0.1,0.2,1.5,0.6",  # out of range
        "0.5,0.2,0.4,0.6",  # x1 < x0
        "0.1,0.2,0.105,0.6",  # too narrow (accidental click)
        "0.1,0.2,0.6,0.203",  # too short
    ],
)
def test_parse_rejects_invalid_zones(texto):
    with pytest.raises(ValueError):
        NameZone.parse(texto)


def test_page_rect_is_the_zone_in_page_fractions():
    # Page fractions, not header-crop ones: the crop's height can change.
    assert NameZone(0.4, 0.15, 0.9, 0.29).page_rect(with_margin=False) == (0.4, 0.15, 0.9, 0.29)


def test_page_rect_margin_expands_and_clamps_to_the_page():
    zona = NameZone(0.4, 0.15, 0.9, 0.2)
    x0, y0, x1, y1 = zona.page_rect(with_margin=True)
    assert x0 == pytest.approx(0.4 - MARGIN_X)
    assert x1 == pytest.approx(0.9 + MARGIN_X)
    assert y0 == pytest.approx(0.15 - MARGIN_Y)
    assert y1 == pytest.approx(0.2 + MARGIN_Y)

    # a zone touching the page edges can't grow past them
    assert NameZone(0.0, 0.0, 1.0, 1.0).page_rect(with_margin=True)[:3] == (0.0, 0.0, 1.0)


@pytest.fixture
def pdf_con_texto(tmp_path):
    """One A4 page with a dark bar in the top-right area only -- a stand-in
    for a handwritten name, no real student data needed (runs in CI)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.draw_rect(pymupdf.Rect(300, 150, 550, 180), color=(0, 0, 0), fill=(0, 0, 0))
    ruta = tmp_path / "zona.pdf"
    doc.save(ruta)
    doc.close()
    with PdfSource(ruta) as pdf:
        yield pdf


def test_ink_fraction_sees_ink_only_where_there_is_some(pdf_con_texto):
    con_tinta = (300 / 595, 150 / 842, 550 / 595, 180 / 842)
    vacia = (20 / 595, 150 / 842, 270 / 595, 180 / 842)
    assert pdf_con_texto.ink_fraction(0, con_tinta) > 0.9
    assert pdf_con_texto.ink_fraction(0, vacia) == 0.0


def test_region_image_renders_just_that_area(pdf_con_texto):
    png = pdf_con_texto.region_image(0, (0.5, 0.1, 1.0, 0.3), dpi=72)
    pix = pymupdf.Pixmap(png)
    # half the page width / 20% of its height, at 72dpi = 1px per point
    assert pix.width == pytest.approx(595 / 2, abs=2)
    assert pix.height == pytest.approx(842 * 0.2, abs=2)


def test_horizontal_ink_extent_finds_the_inked_columns(pdf_con_texto):
    x0, x1 = pdf_con_texto.horizontal_ink_extent(0, (0.0, 0.0, 1.0, 0.25))
    assert x0 == pytest.approx(300 / 595, abs=0.02)
    assert x1 == pytest.approx(550 / 595, abs=0.02)
    # nothing printed in the bottom half of the page
    assert pdf_con_texto.horizontal_ink_extent(0, (0.0, 0.5, 1.0, 1.0)) is None


def test_page_size(pdf_con_texto):
    assert pdf_con_texto.page_size(0) == (595, 842)
