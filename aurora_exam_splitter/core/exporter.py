"""Writes each exam's PDF where the export's layout puts it
(web/exportacion.py: the main ZIPs and the special cases), and the zips.

The only module that touches disk for output -- this is what makes the
"confirm before creating files" UI step a simple gate: nothing here runs
until the user confirms.
"""

import shutil
from collections.abc import Sequence
from pathlib import Path

from .pdf_source import PdfSource


def write_exam_pdfs(
    exams: Sequence[tuple[Sequence[int], Path]], pdf: PdfSource, skip: set[int] | frozenset[int] = frozenset()
) -> list[Path]:
    """Each PDF of the export: `exams` as (its pages, path) -- an exam's
    pages, or one problem's --, minus those in `skip` (blank pages the user
    chose to leave out, core/blank_pages.py), the folders made as needed.
    Where each goes and its name are decided before (web/exportacion.py).
    Returns the paths written, in order."""
    written = []
    for paginas, ruta in exams:
        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(pdf.extract_pages(paginas, skip))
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
