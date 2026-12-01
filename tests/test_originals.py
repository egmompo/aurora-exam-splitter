"""core/originals.py on synthetic PDFs (runs in CI): scanned pages matched
to the originals they were printed from -- two models that differ only in
a few lines, a separate formula sheet, scans shrunk a little and written
on, an answer page that matches nothing, a page scanned upside down."""

import numpy as np
import pymupdf
import pytest

from aurora_exam_splitter.core import originals as o
from aurora_exam_splitter.core.pdf_source import PdfSource


def _examen(doc: pymupdf.Document, modelo: str) -> None:
    """A two-page original: a cover with the model's own questions, and a
    statement page."""
    p = doc.new_page()
    p.insert_text((72, 60), "EXAMEN FINAL", fontsize=24)
    p.draw_rect(pymupdf.Rect(60, 80, 540, 140), width=2)
    p.insert_text((72, 110), "NOMBRE Y APELLIDOS:", fontsize=11)
    verbo = "calcula " if modelo == "A" else "deriva "
    for k in range(12):  # the model's questions: different text per model
        p.insert_text((72, 200 + 30 * k), f"{modelo} pregunta {k + 1}: " + verbo * (3 + k % 4), fontsize=11)
    p = doc.new_page()
    for k in range(20):
        p.insert_text((72, 80 + 32 * k), f"Ejercicio {k + 1}: enunciado comun a los dos modelos " * 1, fontsize=11)


def _formulas(doc: pymupdf.Document) -> None:
    p = doc.new_page()
    for col in (60, 320):
        for k in range(30):
            p.insert_text((col, 60 + 24 * k), f"f{k}(x) = sin(x)^{k} + C", fontsize=10)


def _escanear(origen: pymupdf.Page, destino: pymupdf.Document, *, escala=0.93, girar=False, escribir=True) -> None:
    """The page as a scanner would give it: an image, slightly shrunk and
    shifted, with handwriting-like strokes, maybe upside down."""
    pix = origen.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY)
    g = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.stride)[:, : pix.w].copy()
    if escribir:
        rng = np.random.default_rng(len(destino))
        for _ in range(25):
            y, x = int(rng.integers(150, pix.h - 50)), int(rng.integers(50, pix.w - 200))
            g[y:y + 2, x:x + int(rng.integers(40, 160))] = 30
    if girar:
        g = g[::-1, ::-1].copy()
    imagen = pymupdf.Pixmap(pymupdf.csGRAY, pix.w, pix.h, g.tobytes(), False)
    pagina = destino.new_page(width=origen.rect.width, height=origen.rect.height)
    r = pagina.rect
    caja = pymupdf.Rect(r.width * 0.03, r.height * 0.02, r.width * (0.03 + escala), r.height * (0.02 + escala))
    pagina.insert_image(caja, pixmap=imagen)


@pytest.fixture
def escenario(tmp_path):
    rutas = {}
    for nombre, construir in (("Modelo A.pdf", lambda d: _examen(d, "A")), ("Modelo B.pdf", lambda d: _examen(d, "B")),
                              ("Formulas.pdf", _formulas)):
        doc = pymupdf.open()
        construir(doc)
        doc.save(tmp_path / nombre)
        rutas[nombre] = tmp_path / nombre
    # The scan: exam A (cover, statement, formula sheet, an answer page),
    # exam B (cover upside down, statement).
    a, b, f = (pymupdf.open(rutas[n]) for n in ("Modelo A.pdf", "Modelo B.pdf", "Formulas.pdf"))
    scan = pymupdf.open()
    _escanear(a[0], scan)
    _escanear(a[1], scan)
    _escanear(f[0], scan, escala=0.97)
    respuestas = pymupdf.open()
    p = respuestas.new_page()
    for y in range(100, 800, 30):
        p.draw_line((60, y), (540, y), width=0.5)
    _escanear(p, scan)
    _escanear(b[0], scan, girar=True)
    _escanear(b[1], scan)
    scan.save(tmp_path / "scans.pdf")
    paginas = {}
    for nombre, ruta in rutas.items():
        with PdfSource(ruta) as pdf:
            for i in range(pdf.page_count):
                paginas[(nombre, i)] = pdf.darkness(i)
    with PdfSource(tmp_path / "scans.pdf") as pdf:
        oscuridades = [pdf.darkness(i) for i in range(pdf.page_count)]
    return o.Originals(paginas), oscuridades


def test_cada_pagina_escaneada_se_empareja_con_su_original(escenario):
    originales, paginas = escenario
    m = {i: originales.match(d) for i, d in enumerate(paginas)}
    assert (m[0].file, m[0].page, m[0].turned) == ("Modelo A.pdf", 0, False)
    assert (m[1].file, m[1].page) in {("Modelo A.pdf", 1), ("Modelo B.pdf", 1)}  # common to both models
    assert {(m[1].file, m[1].page), *m[1].copies} == {("Modelo A.pdf", 1), ("Modelo B.pdf", 1)}
    assert (m[2].file, m[2].page) == ("Formulas.pdf", 0)
    assert m[3] is None  # an answer page: printed by neither
    assert (m[4].file, m[4].page, m[4].turned) == ("Modelo B.pdf", 0, True)  # B's cover, upside down


def test_modelos_por_examen_y_originales_sin_usar(escenario):
    originales, paginas = escenario
    m = {i: x for i, d in enumerate(paginas) if (x := originales.match(d)) is not None}
    cortes = [0, 4]
    # B's cover is upside down here: still B's (the detector turns such a
    # cover upright before; the model doesn't depend on it).
    assert o.model_files(cortes, m) == ["Modelo A.pdf", "Modelo B.pdf"]
    assert o.exam_models(cortes, m) == {0: "Modelo A.pdf", 4: "Modelo B.pdf"}
    assert o.unused_files(originales.files, m) == []
    sin_formulas = {i: x for i, x in m.items() if x.file != "Formulas.pdf"}
    assert o.unused_files(originales.files, sin_formulas) == ["Formulas.pdf"]


def test_sin_portada_reconocida_el_modelo_es_desconocido():
    assert o.exam_models([0, 6], {}) == {0: None, 6: None}
    assert o.model_files([0, 6], {}) == []
