"""Writes each exam's PDF where the export's layout puts it
(web/exportacion.py), the special cases, and the output zips.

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


def write_exam_pdfs(
    exams: Sequence[tuple[int, int, Path]], pdf: PdfSource, skip: set[int] | frozenset[int] = frozenset()
) -> list[Path]:
    """Each exam as its own PDF: `exams` as (start page, end page, path),
    pages [start, end) minus those in `skip` (blank pages the user chose to
    leave out, core/blank_pages.py), the folders made as needed. Where each
    goes and its name are decided before (web/exportacion.py). Returns the
    paths written, in order."""
    written = []
    for inicio, fin, ruta in exams:
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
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
    """Writes the kinds of exam the Moodle export leaves out -- a matched
    student with no Moodle id, and a split matched to no
    student at all -- as flat PDF files (no assignsubmission_file folder
    convention; these were never going into a Moodle bulk upload anyway)
    instead of silently dropping that content.

    Deliberately written to a SEPARATE directory/zip by the caller, never
    merged into the main ZIPs: their contract is "ready for direct Moodle
    bulk upload" (Moodle's importer skips a file whose path holds no
    student folder, but a separate ZIP keeps that contract obvious).

    A "00-" prefix sorts these first in any file listing, so they can't be
    missed/ignored once downloaded. Filenames carry whatever's actually
    known: the student's name for a missing Moodle id (we know exactly
    who), the page number for a missing student (we don't know who at
    all, but the page number says exactly where to go look: `page_name`
    names it -- in its own scanned file, with several -- else "pagina-N",
    1-indexed). Pages in `skip` are left out, as in write_exam_pdfs().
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
