import numpy as np
import pymupdf
import pytest

from aurora_exam_splitter.core import cover_look
from aurora_exam_splitter.core.boundary_detector import RapidOcrBoundaryDetector
from aurora_exam_splitter.core.pdf_source import PdfSource


def _sin_texto(_imagen):
    """A stand-in OCR engine that reads nothing: the look alone decides."""
    return None, 0.0


def _con_texto(textos):
    """A stand-in OCR engine reading these texts, one line each, in order."""
    llamadas = iter(textos)
    caja = [[10, 10], [200, 10], [200, 30], [10, 30]]
    return lambda _imagen: ([[caja, next(llamadas), 0.99]], 0.0)


def _pdf_portadas_y_hojas(path, tipos: str):
    """One page per letter: "P" a cover (big dark blocks, like a printed
    statement), "Q" another model's cover that looks different (tall
    bars), "H" an answer sheet (a thin rule only); an even page after
    each so odd pages are the candidates."""
    doc = pymupdf.open()
    for tipo in tipos:
        pagina = doc.new_page()
        if tipo == "P":
            for y in (40, 110, 180):
                pagina.draw_rect(pymupdf.Rect(60, y, 540, y + 40), fill=(0, 0, 0))
        elif tipo == "Q":
            for x in (60, 250, 440):
                pagina.draw_rect(pymupdf.Rect(x, 30, x + 90, 220), fill=(0, 0, 0))
        else:
            pagina.draw_line((60, 60), (540, 60), width=1)
        doc.new_page()
    doc.save(path)
    doc.close()


def test_fingerprint_of_a_blank_band_is_zero_and_similarity_is_cosine():
    blanco = np.full((60, 200, 3), 255, dtype=np.uint8)
    assert not cover_look.fingerprint(blanco, 0.2).any()

    pagina = np.full((60, 200), 255, dtype=np.uint8)
    pagina[10:30, 20:180] = 0
    huella = cover_look.fingerprint(pagina, 0.2)
    assert np.linalg.norm(huella) == pytest.approx(1.0)
    assert cover_look.similarities({0: huella, 2: huella, 4: -huella}) == {0: 1.0, 2: 1.0, 4: -1.0}


def test_fingerprint_ignores_channel_order():
    rng = np.random.default_rng(0)
    rgb = rng.integers(0, 256, (60, 200, 3), dtype=np.uint8)
    assert np.allclose(cover_look.fingerprint(rgb, 0.3), cover_look.fingerprint(rgb[:, :, ::-1], 0.3))


def test_covers_keeps_the_first_page_and_those_from_the_threshold_up():
    puntos = {0: 1.0, 2: 0.2, 4: cover_look.COVER, 6: cover_look.COVER - 0.01, 8: 0.95}
    assert cover_look.covers(puntos) == [0, 4, 8]
    assert cover_look.covers({}) == []


def test_the_detector_splits_by_look(tmp_path):
    _pdf_portadas_y_hojas(tmp_path / "e.pdf", "PHHPHPHH")
    detector = RapidOcrBoundaryDetector(ocr_engine=_sin_texto)
    with PdfSource(tmp_path / "e.pdf") as pdf:
        assert detector.detect(pdf) == [0, 6, 10]
    assert detector.cover_scores[6] >= cover_look.SURELY_COVER
    assert detector.cover_scores[2] < cover_look.SURELY_NOT_COVER


# FINAL covers (P) and PARCIAL covers that look different (Q), no originals.
MEZCLA, TEXTOS_MEZCLA = "PHQHPHQH", ["EXAMEN FINAL", "", "EXAMEN PARCIAL", "", "EXAMEN FINAL", "",
                                     "EXAMEN PARCIAL", ""]


def test_a_model_whose_covers_look_different_is_found_by_its_word(tmp_path):
    _pdf_portadas_y_hojas(tmp_path / "e.pdf", MEZCLA)
    with PdfSource(tmp_path / "e.pdf") as pdf:
        sin = RapidOcrBoundaryDetector(ocr_engine=_con_texto(TEXTOS_MEZCLA))
        assert sin.detect(pdf) == [0, 8]  # the look alone: page 1's covers only
    with PdfSource(tmp_path / "e.pdf") as pdf:
        con = RapidOcrBoundaryDetector(ocr_engine=_con_texto(TEXTOS_MEZCLA), model_words=["FINAL", "PARCIAL"])
        assert con.detect(pdf) == [0, 4, 8, 12]
        assert con.cover_scores[12] >= cover_look.SURELY_COVER


def test_a_model_word_on_the_answer_sheets_doesnt_make_them_covers(tmp_path):
    """"Examen parcial -- hoja de respuestas" on every sheet: covers are
    never on consecutive sheets, so those pages aren't taken for covers."""
    _pdf_portadas_y_hojas(tmp_path / "e.pdf", "PHHPHH")
    textos = ["EXAMEN PARCIAL", "PARCIAL hoja", "PARCIAL hoja", "EXAMEN PARCIAL", "PARCIAL hoja", "PARCIAL hoja"]
    detector = RapidOcrBoundaryDetector(ocr_engine=_con_texto(textos), model_words=["PARCIAL"])
    with PdfSource(tmp_path / "e.pdf") as pdf:
        assert detector.detect(pdf) == [0, 6]


def _paginas(path, tipos: str):
    """One page per letter, no blank pages in between: "P" a cover (big
    dark blocks), "S" a statement's second page (two tall bars), "H" an
    answer sheet (a thin rule), "-" blank; lower case ("p", "s"): that
    page scanned upside down."""
    doc = pymupdf.open()
    for letra in tipos:
        pagina = doc.new_page()
        tipo = letra.upper()
        if letra != tipo:
            pagina.set_rotation(180)
        if tipo == "P":
            for y in (40, 110, 180):
                pagina.draw_rect(pymupdf.Rect(60, y, 540, y + 40), fill=(0, 0, 0))
        elif tipo == "S":
            for x in (60, 330):
                pagina.draw_rect(pymupdf.Rect(x, 40, x + 200, 160), fill=(0, 0, 0))
        elif tipo == "H":
            pagina.draw_line((60, 60), (540, 60), width=1)
    doc.save(path)
    doc.close()


# Exam 2's statement fed face-down: its back (S) on odd page 5, its cover
# (P) on even page 6, where no exam can start.
CARA_ABAJO = "PSH-SPH-"


def test_a_statement_fed_face_down_is_swapped_back(tmp_path):
    _paginas(tmp_path / "e.pdf", CARA_ABAJO)
    detector = RapidOcrBoundaryDetector(ocr_engine=_sin_texto)
    with PdfSource(tmp_path / "e.pdf") as pdf:
        assert detector.detect(pdf) == [0, 4]
        assert detector.face_down == [4] and pdf.swapped_sheets == [4]
        assert detector.cover_scores[4] >= cover_look.SURELY_COVER  # the cover, now on the odd page


@pytest.mark.parametrize("tipos, volteada", [
    ("PSH-PSH-SPH-", True),  # its odd page looks like the covers' backs (S): swapped
    ("PSH-PSH-HPH-", False),  # an answer sheet before it, not a cover's back: left alone
    ("P-H-P-H--PH-", True),  # blank covers' backs: no reference, every even page checked
    ("PSH-PSH-spH-", True),  # flipped over its short edge: face-down AND upside down
    ("P-H-P-H--pH-", True),  # ...with blank covers' backs
], ids=["como-los-reversos", "no-como-los-reversos", "reversos-en-blanco", "ademas-del-reves",
        "ademas-del-reves-reversos-en-blanco"])
def test_the_covers_backs_say_where_a_face_down_statement_can_be(tmp_path, tipos, volteada):
    """The page after each cover (its back, scanned) is the reference for a
    face-down statement's odd page: only an odd page like them is checked;
    when the backs share no look (blank), every even page after a
    non-cover is."""
    _paginas(tmp_path / "e.pdf", tipos)
    detector = RapidOcrBoundaryDetector(ocr_engine=_sin_texto)
    with PdfSource(tmp_path / "e.pdf") as pdf:
        cortes = detector.detect(pdf)
        girada = tipos[8:10].islower()
        assert pdf.turned_pages == ([8, 9] if girada else [])  # both pages of that sheet, upright again
    assert detector.face_down == ([8] if volteada else [])
    assert cortes == ([0, 4, 8] if volteada else [0, 4])



def _huella_aleatoria(semilla, base=None, ruido=0.0):
    rng = np.random.default_rng(semilla)
    v = base + ruido * rng.standard_normal(base.shape) if base is not None else rng.standard_normal(200)
    v = v - v.mean()
    return v / np.linalg.norm(v)


def test_the_median_of_the_covers_is_the_reference_not_one_of_them():
    """One cover with writing on it (far from the others) as the reference
    left every other cover doubtful; their median doesn't (cover_look.consensus)."""
    plantilla = _huella_aleatoria(0)
    portadas = {p: _huella_aleatoria(p + 1, plantilla, 0.03) for p in range(0, 20, 4)}
    rayada = _huella_aleatoria(99, plantilla, 0.09)  # page 0: scribbled on
    huellas = {**portadas, 0: rayada, 2: _huella_aleatoria(7)}  # page 2: an answer sheet
    sola = cover_look.similarities(huellas, [rayada])
    assert all(sola[p] < cover_look.SURELY_COVER for p in (4, 8, 12, 16))  # doubtful against the scribbled one
    consenso = cover_look.consensus(huellas, [0, 4, 8, 12, 16], [rayada])
    mediana = cover_look.similarities(huellas, consenso)
    assert all(mediana[p] >= cover_look.SURELY_COVER for p in (4, 8, 12, 16))  # every other cover: clear
    assert mediana[0] < mediana[4]  # the scribbled one is the odd one out, not the bar
    assert mediana[2] < cover_look.SURELY_NOT_COVER


def test_consensus_keeps_the_reference_with_too_few_covers_and_one_per_model():
    a, b = _huella_aleatoria(1), _huella_aleatoria(2)
    huellas = {0: a, 4: _huella_aleatoria(3, a, 0.02), 8: _huella_aleatoria(4, b, 0.02)}
    assert cover_look.consensus(huellas, [0, 4], [a])[0] is a  # two covers: not enough
    # Two models: each reference only from its own covers.
    huellas.update({12: _huella_aleatoria(5, a, 0.02), 16: _huella_aleatoria(6, b, 0.02),
                    20: _huella_aleatoria(8, b, 0.02)})
    ra, rb = cover_look.consensus(huellas, [0, 4, 8, 12, 16, 20], [a, b])
    assert float(ra @ a) > 0.95 > float(ra @ b) and float(rb @ b) > 0.95 > float(rb @ a)
