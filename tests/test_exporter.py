import zipfile

import pymupdf
import pytest

from aurora_exam_splitter.core.exporter import write_exam_pdfs, zip_output
from aurora_exam_splitter.core.pdf_source import PdfSource


@pytest.fixture
def tiny_pdf(tmp_path):
    path = tmp_path / "tiny.pdf"
    doc = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    doc.save(path)
    doc.close()
    return path


def _open(path):
    from aurora_exam_splitter.core.pdf_source import PdfSource

    return PdfSource(path)


def test_write_exam_pdfs_writes_each_exam_at_its_path(tiny_pdf, tmp_path):
    destino = tmp_path / "salida" / "Grupo A" / "Curie Marie_9001_assignsubmission_file" / "111-MC.pdf"
    with _open(tiny_pdf) as pdf:
        written = write_exam_pdfs([(range(0, 2), destino)], pdf)
    assert written == [destino] and destino.is_file()
    with pymupdf.open(destino) as d:
        assert d.page_count == 2


def test_zip_output_has_no_wrapper_folder(tmp_path):
    out_dir = tmp_path / "carpetas_para_moodle"
    (out_dir / "studentA").mkdir(parents=True)
    (out_dir / "studentA" / "111.pdf").write_bytes(b"%PDF-fake")
    (out_dir / "studentB").mkdir(parents=True)
    (out_dir / "studentB" / "222.pdf").write_bytes(b"%PDF-fake")

    zip_path = zip_output(out_dir, tmp_path / "salida.zip")

    with zipfile.ZipFile(zip_path) as zf:
        names = set(zf.namelist())

    assert "studentA/111.pdf" in names
    assert "studentB/222.pdf" in names
    # must NOT be nested under an extra wrapper folder
    assert not any(n.startswith("carpetas_para_moodle/") for n in names)


def test_skipped_pages_are_left_out_and_the_rest_keep_their_order(tmp_path):
    # Blank pages left out (core/blank_pages.py): each page carries its
    # number as text, so the exported PDF shows which ones made it.
    path = tmp_path / "numerado.pdf"
    doc = pymupdf.open()
    for n in range(8):
        doc.new_page().insert_text((72, 72), f"pagina {n}")
    doc.save(path)
    doc.close()
    with _open(path) as pdf:
        [moodle] = write_exam_pdfs([(range(0, 6), tmp_path / "m" / "1.pdf")], pdf, skip={1, 3, 4})

    with pymupdf.open(moodle) as d:
        assert [p.get_text().strip() for p in d] == ["pagina 0", "pagina 2", "pagina 5"]


def test_pages_out_of_order_and_apart_in_one_pdf(tmp_path):
    """One problem's pages: not together, in the order given."""
    doc = pymupdf.open()
    for i in range(6):
        doc.new_page().insert_text((72, 72), f"pagina {i}")
    doc.save(tmp_path / "e.pdf")
    doc.close()
    with PdfSource(tmp_path / "e.pdf") as pdf:
        [ruta] = write_exam_pdfs([((4, 5, 1), tmp_path / "p.pdf")], pdf, skip={5})
    hecho = pymupdf.open(ruta)
    assert [p.get_text().strip() for p in hecho] == ["pagina 4", "pagina 1"]
