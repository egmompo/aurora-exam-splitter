import zipfile

import pymupdf
import pytest

from aurora_exam_splitter.core.exporter import write_moodle_folders, write_special_cases, zip_output
from aurora_exam_splitter.core.roster import Student
from aurora_exam_splitter.core.split_plan import ExamAssignment, UnassignedSplit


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


def test_write_moodle_folders_creates_expected_structure(tiny_pdf, tmp_path):
    assignments = [
        ExamAssignment(
            student=Student(id_alumno="111", nombre="Ana Garcia"),
            start_page=0,
            end_page=2,
            id_moodle="9001",
        ),
        ExamAssignment(
            student=Student(id_alumno="222", nombre="Luis Perez"),
            start_page=2,
            end_page=4,
            id_moodle=None,  # should be skipped
        ),
    ]
    out_dir = tmp_path / "carpetas_para_moodle"

    with _open(tiny_pdf) as pdf:
        written = write_moodle_folders(assignments, pdf, out_dir)

    assert len(written) == 1
    expected_folder = out_dir / "Ana Garcia_9001_assignsubmission_file"
    assert expected_folder.is_dir()
    assert (expected_folder / "111.pdf").is_file()
    assert not (out_dir / "Luis Perez_assignsubmission_file").exists()


def test_an_underscore_in_the_name_never_reaches_the_moodle_folder(tiny_pdf, tmp_path):
    # Moodle reads the participant id as the folder name's second '_' piece:
    # "Marie_Sklodowska Curie_9001_..." would read "Sklodowska Curie" as the id and skip it.
    assignments = [
        ExamAssignment(
            student=Student(id_alumno="111", nombre="Marie_Sklodowska  Curie"),
            start_page=0,
            end_page=2,
            id_moodle="9001",
        )
    ]
    out_dir = tmp_path / "carpetas_para_moodle"

    with _open(tiny_pdf) as pdf:
        written = write_moodle_folders(assignments, pdf, out_dir)

    carpeta = written[0].parent.name
    assert carpeta == "Marie Sklodowska Curie_9001_assignsubmission_file"
    assert carpeta.split("_")[1] == "9001"


def test_write_special_cases_exports_missing_moodle_id_by_name(tiny_pdf, tmp_path):
    assignments = [
        ExamAssignment(
            student=Student(id_alumno="222", nombre="Luis Perez"),
            start_page=2,
            end_page=4,
            id_moodle=None,  # write_moodle_folders would silently skip this one
        ),
    ]
    out_dir = tmp_path / "casos_especiales"

    with _open(tiny_pdf) as pdf:
        written = write_special_cases(assignments, [], pdf, out_dir)

    assert len(written) == 1
    assert (out_dir / "00-sin-id-en-la-tarea_Luis Perez.pdf").is_file()


def test_write_special_cases_exports_unassigned_splits_by_page_number(tiny_pdf, tmp_path):
    unassigned = [UnassignedSplit(start_page=2, end_page=4)]
    out_dir = tmp_path / "casos_especiales"

    with _open(tiny_pdf) as pdf:
        written = write_special_cases([], unassigned, pdf, out_dir)

    assert len(written) == 1
    # +1: human-facing page numbers are 1-indexed everywhere in this app.
    assert (out_dir / "00-sin-estudiante_pagina-3.pdf").is_file()


def test_write_special_cases_ignores_fully_resolved_assignments(tiny_pdf, tmp_path):
    assignments = [
        ExamAssignment(
            student=Student(id_alumno="111", nombre="Ana Garcia"),
            start_page=0,
            end_page=2,
            id_moodle="9001",  # has everything -- write_moodle_folders handles this one
        ),
    ]
    out_dir = tmp_path / "casos_especiales"

    with _open(tiny_pdf) as pdf:
        written = write_special_cases(assignments, [], pdf, out_dir)

    assert written == []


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
    alumno = ExamAssignment(Student("1", "Ana Garcia"), start_page=0, end_page=6, id_moodle="9")
    sin_moodle = ExamAssignment(Student("2", "Luis Perez"), start_page=6, end_page=8, id_moodle=None)

    with _open(path) as pdf:
        [moodle] = write_moodle_folders([alumno], pdf, tmp_path / "m", skip={1, 3, 4})
        [especial] = write_special_cases([sin_moodle], [], pdf, tmp_path / "e", skip={7})

    with pymupdf.open(moodle) as d:
        assert [p.get_text().strip() for p in d] == ["pagina 0", "pagina 2", "pagina 5"]
    with pymupdf.open(especial) as d:
        assert [p.get_text().strip() for p in d] == ["pagina 6"]
