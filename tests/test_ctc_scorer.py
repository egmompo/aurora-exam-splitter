"""CTC word spotting (core/ctc_scorer.py), which the real-data tests only
reach with sample exams -- synthetic, so it runs on every push."""

import numpy as np
import pymupdf
import pytest

from aurora_exam_splitter.core import ctc_scorer

# ---------------------------------------------------------------------------
# CTC word spotting on hand-built recogniser output
# ---------------------------------------------------------------------------

# A tiny charset: blank + a..z; the letters matrix maps each class to its letter.
LETRAS = np.eye(26, 27, k=1, dtype=np.float32)


def _salida(texto: str, ruido: float = 0.02) -> np.ndarray:
    """Frames x (blank + a..z) probabilities spelling `texto` the way a CTC
    recogniser does: each letter's frame, then a blank frame."""
    marcos = []
    for c in texto:
        for clase in (1 + ord(c) - ord("a"), 0):
            fila = np.full(27, ruido / 26)
            fila[clase] = 1 - ruido
            marcos.append(fila)
    return np.array(marcos)


def _puntos(texto, partes):
    idx, longitudes = ctc_scorer._part_indices(partes)
    return dict(zip(partes, ctc_scorer._spot(_salida(texto), LETRAS, idx, longitudes), strict=True))


def test_a_part_written_in_the_line_scores_near_100_wherever_it_is():
    puntos = _puntos("xxnielsbohryy", ["niels", "bohr", "enrico"])
    assert puntos["niels"] > 95 and puntos["bohr"] > 95
    assert puntos["enrico"] < 30


def test_a_misread_letter_costs_some_score_but_still_beats_a_different_name():
    puntos = _puntos("faradey", ["faraday", "maxwell"])  # one letter misread
    assert 30 < puntos["faraday"] < 95
    assert puntos["faraday"] > puntos["maxwell"] + 20


def test_repeated_letters_need_the_blank_between_them():
    # "aa" needs a blank between its two a's: a line reading a single "a"
    # doesn't contain it.
    puntos = _puntos("xay", ["aa", "xay"])
    assert puntos["xay"] > 95
    assert puntos["aa"] < 50


# ---------------------------------------------------------------------------
# The real recogniser (PP-OCRv5 Latin, downloaded on first use)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_real_recogniser_spots_a_printed_name_in_a_rendered_line():
    from aurora_exam_splitter.core.boundary_detector import build_ocr_engine

    build_ocr_engine()  # makes sure the models are downloaded
    doc = pymupdf.open()
    pagina = doc.new_page(width=595, height=842)
    pagina.insert_text((60, 120), "Apellidos: Faraday Maxwell", fontsize=22)
    pix = pagina.get_pixmap(clip=pymupdf.Rect(0, 0, 595, 842 * 0.3), dpi=200)
    imagen = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3].copy()
    doc.close()

    scorer = ctc_scorer.CtcLineScorer(lambda _pagina: imagen, height_fraction=0.3)
    caja = (50 / 595, 95 / 842, 360 / 595, 128 / 842)  # the line, page fractions
    puntos = scorer.score(0, [caja], ["faraday", "maxwell", "kelvin", "thomson"])[0]
    assert puntos[0] > 80 and puntos[1] > 80  # written there
    assert max(puntos[2], puntos[3]) < puntos[0] - 30  # not written there
