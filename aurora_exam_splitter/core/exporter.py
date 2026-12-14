"""Writes the Moodle folder structure (or, without Moodle's assignment
table, PDFs named after each student or numbered), the special cases, and
the output zips.

The only module that touches disk for output -- this is what makes the
"confirm before creating files" UI step a simple gate: nothing here runs
until the user confirms.
"""

import shutil
from collections.abc import Callable, Sequence
from pathlib import Path

from .ids import sanitize_filename
from .pdf_source import PdfSource
from .split_plan import ExamAssignment, UnassignedSplit


def _sin_guiones_bajos(nombre: str) -> str:
    """A name for a Moodle folder: Moodle's import splits the folder name at
    '_' and takes the second piece as the participant id, so an underscore
    inside the name would move the id and the student's file would be
    skipped without a word. Underscores become spaces (runs of them, one)."""
    return " ".join(nombre.replace("_", " ").split())


def write_moodle_folders(
    assignments: list[ExamAssignment], pdf: PdfSource, out_dir: Path, skip: set[int] | frozenset[int] = frozenset()
) -> list[Path]:
    """Writes one folder per assignment with a Moodle id, named
    '<Nombre Apellidos>_<id_moodle>_assignsubmission_file', each containing
    '<id_alumno>.pdf'. Assignments without a Moodle id are skipped here --
    see write_special_cases() below, which is what actually exports them,
    deliberately into a separate directory/zip rather than silently
    dropping that content. Pages in `skip` (blank pages the user chose to
    leave out, core/blank_pages.py) are left out of every PDF. Returns the
    list of PDF paths written.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    written = []
    for assignment in assignments:
        if assignment.id_moodle is None:
            continue

        nombre_carpeta = sanitize_filename(
            f"{_sin_guiones_bajos(assignment.student.nombre)}_{assignment.id_moodle}_assignsubmission_file"
        )
        carpeta = out_dir / nombre_carpeta
        carpeta.mkdir(parents=True, exist_ok=True)

        ruta_pdf = carpeta / f"{assignment.student.id_alumno}.pdf"
        ruta_pdf.write_bytes(pdf.extract_range(assignment.start_page, assignment.end_page, skip))
        written.append(ruta_pdf)

    return written


def write_named_pdfs(
    assignments: list[ExamAssignment], pdf: PdfSource, out_dir: Path, skip: set[int] | frozenset[int] = frozenset()
) -> list[Path]:
    """Without the assignment's table (only the course's: no Moodle ids, so
    nothing to bulk-upload): one PDF per student, '<Nombre Apellidos>_<id_alumno>.pdf',
    straight in `out_dir`. Pages in `skip` left
    out, as in write_moodle_folders()."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for assignment in assignments:
        ruta = out_dir / sanitize_filename(f"{assignment.student.nombre}_{assignment.student.id_alumno}.pdf")
        ruta.write_bytes(pdf.extract_range(assignment.start_page, assignment.end_page, skip))
        written.append(ruta)
    return written


def write_numbered_pdfs(
    exams: Sequence[tuple[int, int, int]], pdf: PdfSource, out_dir: Path, skip: set[int] | frozenset[int] = frozenset()
) -> list[Path]:
    """Without any Moodle table (no names to read): each exam as
    '0001.pdf', '0002.pdf'... -- `exams` as (number, start page, end page),
    the number its place in the scanned stack, so a file leads back to
    its pages. Pages in `skip` left out."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for numero, inicio, fin in exams:
        ruta = out_dir / f"{numero:04d}.pdf"
        ruta.write_bytes(pdf.extract_range(inicio, fin, skip))
        written.append(ruta)
    return written


def write_special_cases(
    assignments: list[ExamAssignment],
    unassigned: list[UnassignedSplit],
    pdf: PdfSource,
    out_dir: Path,
    skip: set[int] | frozenset[int] = frozenset(),
    page_name: Callable[[int], str] | None = None,
) -> list[Path]:
    """Writes the kinds of exam write_moodle_folders() above leaves
    out -- a matched student with no Moodle id, and a split matched to no
    student at all -- as flat PDF files (no assignsubmission_file folder
    convention; these were never going into a Moodle bulk upload anyway)
    instead of silently dropping that content.

    Deliberately written to a SEPARATE directory/zip by the caller, never
    merged into write_moodle_folders()'s output: that one's whole contract
    is "ready for direct Moodle bulk upload", and whether an unexpected
    folder name mixed into that batch would just get ignored by Moodle's
    importer or reject the entire upload is unverified (no real Moodle
    instance to test against) -- not a risk worth taking with real exam
    data for the sake of one less zip.

    A "00-" prefix sorts these first in any file listing, so they can't be
    missed/ignored once downloaded. Filenames carry whatever's actually
    known: the student's name for a missing Moodle id (we know exactly
    who), the page number for a missing student (we don't know who at
    all, but the page number says exactly where to go look: `page_name`
    names it -- in its own scanned file, with several -- else "pagina-N",
    1-indexed). Pages in `skip` are left out, as in write_moodle_folders().
    Returns the list of PDF paths written.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []

    for assignment in assignments:
        if assignment.id_moodle is not None:
            continue
        nombre_archivo = sanitize_filename(f"00-sin-id-en-la-tarea_{assignment.student.nombre}.pdf")
        ruta = out_dir / nombre_archivo
        ruta.write_bytes(pdf.extract_range(assignment.start_page, assignment.end_page, skip))
        written.append(ruta)

    for split in unassigned:
        # +1: human-facing page numbers throughout this app are 1-indexed
        # (see "Página N" everywhere in the UI), start_page is 0-indexed.
        pagina = page_name(split.start_page) if page_name else f"pagina-{split.start_page + 1}"
        nombre_archivo = sanitize_filename(f"00-sin-estudiante_{pagina}.pdf")
        ruta = out_dir / nombre_archivo
        ruta.write_bytes(pdf.extract_range(split.start_page, split.end_page, skip))
        written.append(ruta)

    return written


def zip_output(out_dir: Path, zip_path: Path) -> Path:
    """Zips the *contents* of out_dir (not out_dir itself), so the zip's
    top-level entries are the student folders themselves, with no wrapper
    folder. Pure stdlib (zipfile via shutil.make_archive) -- no system
    dependency, cross-platform by construction.
    """
    out_dir = Path(out_dir)
    zip_path = Path(zip_path)
    archive_path = shutil.make_archive(
        base_name=str(zip_path.with_suffix("")),
        format="zip",
        root_dir=out_dir,
    )
    return Path(archive_path)
