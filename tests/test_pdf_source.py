"""PdfSource helpers that need no real scans: joining several scanned PDFs."""

import pymupdf

from aurora_exam_splitter.core.pdf_source import PdfSource, join_pdfs


def _pdf(ruta, textos, rotacion=0):
    doc = pymupdf.open()
    for texto in textos:
        pagina = doc.new_page()
        pagina.insert_text((72, 72), texto)
        pagina.set_rotation(rotacion)
    doc.save(ruta)
    doc.close()
    return ruta


def test_une_los_pdf_en_orden_y_da_donde_empieza_cada_uno(tmp_path):
    a = _pdf(tmp_path / "a.pdf", ["a1", "a2", "a3"])  # odd count: an exam may go on in the next file
    b = _pdf(tmp_path / "b.pdf", ["b1", "b2"], rotacion=180)
    c = _pdf(tmp_path / "c.pdf", ["c1", "c2", "c3", "c4"])
    destino = tmp_path / "unido.pdf"

    assert join_pdfs([a, b, c], destino) == [0, 3, 5]
    with PdfSource(destino) as unido:
        assert unido.page_count == 9
    with pymupdf.open(destino) as doc:
        assert [p.get_text().strip() for p in doc] == ["a1", "a2", "a3", "b1", "b2", "c1", "c2", "c3", "c4"]
        assert [p.rotation for p in doc] == [0, 0, 0, 180, 180, 0, 0, 0, 0]  # each file's rotation kept


def test_contrast_image_keeps_the_colours_and_darkens_faint_marks(tmp_path):
    """The cleaning screen's thumbnail: in colour (a red logo stays red), the
    paper white, and a faint grey mark stretched clearly darker."""
    import numpy as np

    doc = pymupdf.open()
    pagina = doc.new_page()
    pagina.draw_rect(pymupdf.Rect(50, 50, 250, 150), fill=(0.9, 0.1, 0.1))  # a red logo
    pagina.draw_rect(pymupdf.Rect(300, 400, 500, 500), fill=(0.8, 0.8, 0.8))  # faint pencil
    doc.save(tmp_path / "p.pdf")
    doc.close()
    with PdfSource(tmp_path / "p.pdf") as pdf:
        png = pdf.contrast_image(0, dpi=40)
    imagen = pymupdf.Pixmap(png)
    assert imagen.n == 3
    px = np.frombuffer(imagen.samples, dtype=np.uint8).reshape(imagen.h, imagen.w, 3)
    escala = 40 / 72
    def en(x, y):
        return px[int(y * escala), int(x * escala)].astype(int)
    rojo, gris, papel = en(150, 100), en(400, 450), en(400, 700)
    assert rojo[0] > 150 and rojo[1] < 60 and rojo[2] < 60
    assert (papel > 245).all()
    assert gris.mean() < 0.8 * 255 - 20  # darker than printed (204): it shows
