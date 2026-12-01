import pymupdf
import pytest

from aurora_exam_splitter.core.boundary_detector import RapidOcrBoundaryDetector
from aurora_exam_splitter.core.pdf_source import PdfSource

SYNTHETIC_TEXT = "UNIVERSIDAD"


class _FakeOcrEngine:
    """Stands in for RapidOCR: returns canned text per call, records calls."""

    def __init__(self, texts):
        self._texts = texts
        self.call_count = 0

    def __call__(self, _img_bytes):
        texto = self._texts[self.call_count]
        self.call_count += 1
        return [[None, texto]], None


@pytest.fixture
def two_exam_pdf(tmp_path):
    path = tmp_path / "dos_examenes.pdf"
    doc = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    doc.save(path)
    doc.close()
    return path


def test_injected_ocr_engine_is_reused_not_rebuilt(two_exam_pdf):
    fake = _FakeOcrEngine(["UNIVERSIDAD examen uno", "pagina intermedia"])
    detector = RapidOcrBoundaryDetector(ocr_engine=fake)

    with PdfSource(two_exam_pdf) as pdf:
        boundaries = detector.detect(pdf)

    assert boundaries == [0]
    assert fake.call_count == 2  # one call per candidate (odd) page, no rebuild


def test_detect_reports_progress_per_candidate_page(two_exam_pdf):
    fake = _FakeOcrEngine(["UNIVERSIDAD examen uno", "pagina intermedia"])
    detector = RapidOcrBoundaryDetector(ocr_engine=fake)
    llamadas = []

    with PdfSource(two_exam_pdf) as pdf:
        detector.detect(pdf, on_progress=lambda actual, total: llamadas.append((actual, total)))

    assert llamadas == [(1, 2), (2, 2)]


@pytest.mark.slow
def test_detect_with_real_rapidocr_engine_on_synthetic_pdf(tmp_path):
    """Exercises the REAL RapidOCR engine (real onnxruntime + real cv2, not
    the fake stand-in used elsewhere in this file) against a purely
    synthetic, non-sensitive PDF -- so it can run in CI unconditionally,
    unlike tests that need real exam files. Added after a real incident:
    opencv-python-headless got silently corrupted during a build, producing
    a `ModuleNotFoundError: No module named 'cv2'` crash at runtime that
    every CI check still passed, because no test exercised RapidOCR's real
    cv2 usage there. This test needs nothing -- it must always run.
    """
    path = tmp_path / "sintetico.pdf"
    doc = pymupdf.open()
    pagina = doc.new_page()
    pagina.insert_text((72, 72), SYNTHETIC_TEXT, fontsize=24)
    doc.new_page()  # a second page with no matching text
    doc.save(path)
    doc.close()

    detector = RapidOcrBoundaryDetector()
    with PdfSource(path) as pdf:
        boundaries = detector.detect(pdf)

    assert boundaries == [0]


def test_reading_names_hands_ocr_red_and_blue_swapped_with_line_boxes(tmp_path):
    # A blue mark near the top of page 1. RapidOCR expects BGR; reading
    # names, the detector passes RGB pixels -- red and blue swapped from
    # OCR's point of view (blue ink reads better as "red").
    ruta = tmp_path / "azul.pdf"
    doc = pymupdf.open()
    pagina = doc.new_page(width=595, height=842)
    pagina.draw_rect(pymupdf.Rect(100, 50, 300, 80), color=(0, 0, 1), fill=(0, 0, 1))
    doc.new_page()
    doc.save(ruta)
    doc.close()

    vistas = []

    def motor(imagen):
        vistas.append(imagen)
        alto, ancho = imagen.shape[:2]
        caja = [[0, 0], [ancho / 2, 0], [ancho / 2, alto / 2], [0, alto / 2]]
        return [[caja, "UNIVERSIDAD", 0.9]], None

    detector = RapidOcrBoundaryDetector(
        header_height_fraction=0.3, dpi=72, swap_red_blue=True, ocr_engine=motor
    )
    with PdfSource(ruta) as pdf:
        assert detector.detect(pdf) == [0]
    imagen = vistas[0]
    assert imagen.ndim == 3 and imagen.shape[2] == 3  # raw pixels, not a PNG
    y, x = 65 * imagen.shape[0] // round(842 * 0.3), 200 * imagen.shape[1] // 595
    r, g, b = imagen[y, x]
    assert b > 200 and r < 50  # index 2 holds blue: RGB order, i.e. swapped for a BGR reader
    # Line boxes still come back as page fractions (y over the whole page).
    linea = detector.page_lines[0][0]
    assert linea.box == pytest.approx((0.0, 0.0, 0.5, 0.15), abs=0.01)


def _portada(doc: pymupdf.Document) -> None:
    """A synthetic cover: a title and a printed layout at the top (what
    cover_look compares), and printed text lower down, as real covers have
    (the statement, a footer)."""
    pagina = doc.new_page()
    pagina.insert_text((72, 60), SYNTHETIC_TEXT, fontsize=28)
    pagina.draw_rect(pymupdf.Rect(60, 80, 540, 140), width=2)
    for y in (100, 120):
        pagina.draw_line((70, y), (530, y))
    for y in range(700, 800, 25):
        pagina.insert_text((72, y), "Ejercicio de ejemplo " * 3, fontsize=10)
    pagina.insert_text((500, 825), "1 de 1", fontsize=9)


def _hoja(doc: pymupdf.Document) -> None:
    """A synthetic answer page: lines all over, nothing like a cover."""
    pagina = doc.new_page()
    for y in range(200, 800, 40):
        pagina.draw_line((60, y), (540, y), width=0.5)
    pagina.insert_text((300, 820), "1", fontsize=10)


def test_portada_del_reves_se_gira_antes_del_ocr(tmp_path):
    """A cover stored upside down (its third exam): the detector finds it by
    its bottom band, turns it (PdfSource.turn_upside_down) and OCR then reads
    it upright -- the split isn't lost. Real engine, synthetic PDF: runs in
    CI."""
    path = tmp_path / "del_reves.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        _portada(doc)
        _hoja(doc)
    doc[4].set_rotation(180)
    doc.save(path)
    doc.close()

    detector = RapidOcrBoundaryDetector()
    with PdfSource(path) as pdf:
        assert detector.detect(pdf) == [0, 2, 4]
        assert detector.upside_down == [4] and pdf.turned_pages == [4]


def test_turn_upside_down_reaches_the_export(tmp_path):
    path = tmp_path / "giro.pdf"
    doc = pymupdf.open()
    _portada(doc)
    _hoja(doc)
    doc.save(path)
    doc.close()
    with PdfSource(path) as pdf:
        pdf.turn_upside_down(0)
        assert pdf.turned_pages == [0]
        assert pymupdf.open(stream=pdf.extract_range(0, 2), filetype="pdf")[0].rotation == 180
        pdf.turn_upside_down(0)  # turning back
        assert pdf.turned_pages == []


def test_pagina_1_del_reves_no_hace_girar_las_demas(tmp_path):
    """Page 1 is the reference: if it is the one scanned upside down, the
    other covers look upside down next to it. The detector notices (more
    pages turned than covers the right way up), turns page 1 instead and
    leaves the others as they are."""
    path = tmp_path / "primera_del_reves.pdf"
    doc = pymupdf.open()
    for _ in range(3):
        _portada(doc)
        _hoja(doc)
    doc[0].set_rotation(180)
    doc.save(path)
    doc.close()

    detector = RapidOcrBoundaryDetector()
    with PdfSource(path) as pdf:
        assert detector.detect(pdf) == [0, 2, 4]
        assert detector.upside_down == [0] and pdf.turned_pages == [0]
