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
