"""Pages with nothing from the student, to leave out of the per-student
PDFs: the statement beyond the cover, and the unused faces of the answer
sheets. Every threshold was measured on real exam stacks, every page
called blank checked by eye.

The measure: each page kind (cover back by position; answer sheet front or
back by its print -- page_kinds_by_print) has a printed template -- the per-pixel
median of its pages, aligned by cross-correlation. Each page is aligned to
it tile by tile, and its *marks* are pixels clearly darker than the
template, counted only away from the template's print (next to print,
what alignment leaves over is noise). The page is never blurred: at this
resolution a pen stroke is a pixel or two wide.

Removing a page with an answer on it loses that answer; keeping a blank
one costs nothing. So only blank pages are proposed, doubtful ones are
kept until the user says otherwise, and every proposal is shown to the
user before anything is written.

Pure numpy/OpenCV on darkness arrays: rendering them is PdfSource's job
(PdfSource.darkness), so this module needs no PDF.
"""

from bisect import bisect_right
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

import cv2
import numpy as np

DPI = 60
"""Rendering resolution. At 40 dpi, sub-pixel misalignment of thin printed
lines left tick-sized noise on dense statement pages; 80 was no better."""

EDGE = 0.015
"""Page fraction left out on every side (scanner edges): what
PdfSource.darkness renders. It was 4% until a test stack where an
answer written right at the top of a back fell inside it and the page was
proposed as blank (pages 234, 300)."""

FRONT_EDGE = 0.04
"""Answer sheet fronts leave out more: their top is the printed header
anyway, and on the test stacks this kept every front's class (the
smaller edge everywhere turned a few fronts' doubtful marks into written
ones without any page needing it)."""

HEADER_BAND = 0.15
"""Top share of the page holding an answer sheet front's printed header."""

FRONT_HEADER_SHARE = 0.8
"""A sheet page is a front when at least this share of the printed
header's own ink is on it. Fronts 0.95-1.00 on the test stacks, backs at
most 0.67 even with dense handwriting at the top."""

SHIFT = 12
"""Largest alignment shift searched, in pixels (5 mm at 60 dpi)."""

MARK_DARKNESS = 40
"""A pixel this much darker (0-255) than the template is a mark."""

PRINT_DARKNESS = 60
"""Template darkness that counts as print."""

PRINT_WIDENING = 9
"""Print is widened by this (pixels) before marks next to it are ignored."""

TILES = (4, 3)
"""Rows x columns aligned separately: small rotation or scale between
scans becomes a small local shift per tile."""

MIN_PAGES_FOR_TEMPLATE = 3
"""With fewer pages of a kind, the median isn't a template: an empty one is
used instead, so print counts as marks (kept, never proposed)."""

BLANK_SCORE = 0.00015
"""Below this share of marked free area, a page is blank (proposed for
removal). Every page under it in the test stacks is empty. It was
0.0002 until a cover back with one small handwritten formula scored
0.00018 and was proposed for removal: tiny notes are better kept as
doubtful. Between the two lines on the test stacks, checked by eye:
that formula, a box a student drew around a printed formula, a lone
"(", show-through and specks."""

WRITTEN_SCORE = 0.003
"""From this share, a page is written (not shown). In between: doubtful --
show-through, ticks, short notes, the shortest real answers (0.0011)."""

STATEMENT_MARKED_SHARE = 0.5
"""A statement page kind is suggested for removal unless more than this
share of its pages have marks: then it looks like an answer page (a
multiple-choice test printed on the statement)."""


class PageKind(StrEnum):
    COVER = "portada"
    COVER_BACK = "reverso_portada"
    SHEET_FRONT = "hoja_frente"
    SHEET_BACK = "hoja_reverso"


# Statement pages beyond the cover: by position, the cover's back
# (PageKind.COVER_BACK). With the exam's originals (core/originals.py),
# every page matched to an original page has its own statement kind
# instead (original_kind), so a multi-sheet statement or a formula sheet
# handed in anywhere is told apart by its print.
ORIGINAL_KIND_PREFIX = "original:"


def original_kind(file: str, page: int) -> str:
    """The statement kind of the pages printed from page `page` (0-indexed)
    of the original named `file`."""
    return f"{ORIGINAL_KIND_PREFIX}{page}:{file}"


def parse_original_kind(kind: str) -> tuple[str, int] | None:
    """(file, page) of an original_kind(), or None for any other kind."""
    if not kind.startswith(ORIGINAL_KIND_PREFIX):
        return None
    pagina, archivo = kind[len(ORIGINAL_KIND_PREFIX):].split(":", 1)
    return archivo, int(pagina)


POSITION_KIND_PREFIX = "posicion:"


def position_kind(sheet: int, model: str | None = None) -> str:
    """Without the originals, the statement kind of the front at sheet
    `sheet` (0: the cover's) of each exam -- of `model`'s exams only when
    the statement was found model by model."""
    return f"{POSITION_KIND_PREFIX}{sheet}" + (f":{model}" if model is not None else "")


def parse_position_kind(kind: str) -> tuple[int, str | None] | None:
    """(sheet, model) of a position_kind(), or None for any other kind."""
    if not kind.startswith(POSITION_KIND_PREFIX):
        return None
    hoja, _, modelo = kind[len(POSITION_KIND_PREFIX):].partition(":")
    return int(hoja), (modelo or None)


BACK_KIND_PREFIX = "reverso:"


def back_kind(front_kind: str) -> str:
    """The statement kind of the back of a statement front of `front_kind`
    that has no kind of its own (the blank back of the statement's last
    sheet: the original has no page for it, so nothing matches it)."""
    return BACK_KIND_PREFIX + front_kind


def parse_back_kind(kind: str) -> str | None:
    """The front's kind of a back_kind(), else None."""
    return kind[len(BACK_KIND_PREFIX):] if kind.startswith(BACK_KIND_PREFIX) else None


def with_statement_kinds(kinds: Mapping[int, str], boundaries: list[int],
                         statement_fronts: Mapping[int, str] = {}) -> dict[int, str]:  # noqa: B006
    """`kinds`, with each of `statement_fronts` (front -> its statement
    kind: the statement's sheets found by look without the originals) given
    its kind, and the back of every statement front still an answer sheet's
    side (unprinted, or found by look) a statement kind of its own
    (back_kind), not an answer sheet's back. Covers stay covers."""
    resultado = dict(kinds)
    cortes = set(boundaries)
    for p, k in statement_fronts.items():
        if p in resultado and p not in cortes and resultado[p] in SHEET_KINDS:
            resultado[p] = k
    fines = [*boundaries[1:], max(resultado, default=-1) + 1]
    for inicio, fin in zip(boundaries, fines, strict=True):
        for f in range(inicio + 2, fin - 1, 2):
            if is_statement_kind(resultado[f]) and resultado.get(f + 1) in SHEET_KINDS:
                resultado[f + 1] = back_kind(resultado[f])
    return resultado


def is_statement_kind(kind: str) -> bool:
    return kind != PageKind.COVER and kind not in SHEET_KINDS

SHEET_KINDS = (PageKind.SHEET_FRONT, PageKind.SHEET_BACK)


class MarkClass(StrEnum):
    BLANK = "blanca"
    DOUBTFUL = "dudosa"
    WRITTEN = "escrita"


def mark_class(score: float) -> MarkClass:
    if score < BLANK_SCORE:
        return MarkClass.BLANK
    if score < WRITTEN_SCORE:
        return MarkClass.DOUBTFUL
    return MarkClass.WRITTEN


def page_kinds(boundaries: list[int], total_pages: int) -> dict[int, PageKind]:
    """Every page's kind by its position in its exam: the cover sheet (cover
    and its back), then answer sheets (front, back, front...)."""
    fines = [*boundaries[1:], total_pages]
    kinds = {}
    for inicio, fin in zip(boundaries, fines, strict=True):
        for p in range(inicio, fin):
            o = p - inicio
            if o == 0:
                kinds[p] = PageKind.COVER
            elif o == 1:
                kinds[p] = PageKind.COVER_BACK
            else:
                kinds[p] = PageKind.SHEET_FRONT if o % 2 == 0 else PageKind.SHEET_BACK
    return kinds


def _header_coverage(boundaries: list[int], total_pages: int, page_darkness) -> dict[int, tuple[float, float]] | None:
    """Each answer-sheet page's share of the printed header's own ink (the
    median top band of the fronts by position, aligned) present at its top,
    and at its bottom turned 180 degrees -- (as is, upside down). None
    without a printed header to go by (plain answer paper, or too few
    fronts)."""
    tipos = page_kinds(boundaries, total_pages)
    hojas = [p for p, k in tipos.items() if k in SHEET_KINDS]
    frentes = [p for p in hojas if tipos[p] == PageKind.SHEET_FRONT]
    if len(frentes) < MIN_PAGES_FOR_TEMPLATE:
        return None
    oscuras = {p: page_darkness(p) for p in hojas}
    alto = int(min(d.shape[0] for d in oscuras.values()) * HEADER_BAND)
    ancho = min(d.shape[1] for d in oscuras.values())
    if alto <= 2 * SHIFT:
        return None
    banda = {p: d[:alto, :ancho].astype(np.float32) for p, d in oscuras.items()}
    plantilla = np.median([banda[p] for p in frentes], axis=0).astype(np.float32)
    for _ in range(2):
        plantilla = np.median([_align(banda[p], plantilla) for p in frentes], axis=0).astype(np.float32)
    impreso = plantilla > PRINT_DARKNESS
    if impreso.sum() < 50:  # no printed header to tell them apart
        return None
    nucleo = np.ones((3, 3), np.uint8)

    def cubierto(trozo: np.ndarray) -> float:
        tinta = cv2.dilate((_align(trozo, plantilla) > PRINT_DARKNESS).astype(np.uint8), nucleo)
        return float((tinta.astype(bool) & impreso).sum() / impreso.sum())

    resultado = {}
    for p, d in oscuras.items():
        girada = d[::-1, ::-1][:alto, :ancho].astype(np.float32)  # its bottom band, turned
        resultado[p] = (cubierto(banda[p]), cubierto(girada))
    return resultado


def page_kinds_by_print(boundaries: list[int], total_pages: int, page_darkness) -> dict[int, PageKind]:
    """Page kinds as page_kinds, but each answer-sheet page is a front or a
    back by its print, not its position: sheets are sometimes scanned out
    of front/back order (two fronts in a row), and a front compared
    with the backs' template looks written -- or a back with the fronts',
    its writing hidden as "print". A front carries the printed header: at
    least FRONT_HEADER_SHARE of the header's own ink (_header_coverage) is
    on the page. Without a printed header the positions stay."""
    tipos = page_kinds(boundaries, total_pages)
    cobertura = _header_coverage(boundaries, total_pages, page_darkness)
    if cobertura is None:
        return tipos
    for p, (derecha, _) in cobertura.items():
        tipos[p] = PageKind.SHEET_FRONT if derecha >= FRONT_HEADER_SHARE else PageKind.SHEET_BACK
    return tipos


STATEMENT_TURNED = 0.6
"""A printed cover back whose ink layout, turned 180 degrees, is at least
this similar to its kind's median (and more than as scanned) is upside
down. On the test stacks' printed cover backs: 0.86+ as scanned, 0.08
at most turned."""

PRINTED_SHARE = 0.01
"""A kind's pages count as printed when their median share of print-dark
pixels reaches this; unprinted ones (blank cover backs) have
nothing to tell their orientation by."""


def _ink_grid(d: np.ndarray) -> np.ndarray:
    """The page's ink on a coarse grid (~8.5 mm cells), centred and of unit
    length: cosine similarity is a dot product."""
    g = np.asarray(cv2.resize((d > PRINT_DARKNESS).astype(np.float32), (24, 34), interpolation=cv2.INTER_AREA),
                   dtype=np.float32).ravel()
    g = g - np.float32(g.mean())
    norma = float(np.linalg.norm(g))
    return g / norma if norma > 1e-6 else g


def upside_down_cover_backs(boundaries: list[int], total_pages: int, page_darkness) -> list[int]:
    """Printed cover backs (the statement by position) scanned upside down:
    turned, their ink layout matches the other exams' cover backs (their
    median) better than as scanned. Needs most of them the right way up
    and a printed back (PRINTED_SHARE); else nothing."""
    paginas = [p for p, k in page_kinds(boundaries, total_pages).items() if k == PageKind.COVER_BACK]
    if len(paginas) < MIN_PAGES_FOR_TEMPLATE:
        return []
    oscuras = {p: page_darkness(p) for p in paginas}
    if float(np.median([(d > PRINT_DARKNESS).mean() for d in oscuras.values()])) < PRINTED_SHARE:
        return []
    rejillas = {p: _ink_grid(d) for p, d in oscuras.items()}
    plantilla = np.median(list(rejillas.values()), axis=0)
    plantilla = plantilla - plantilla.mean()
    plantilla = plantilla / (float(np.linalg.norm(plantilla)) or 1.0)
    girada = {p: float(_ink_grid(d[::-1, ::-1]) @ plantilla) for p, d in oscuras.items()}
    return sorted(p for p in paginas
                  if girada[p] >= STATEMENT_TURNED and girada[p] > float(rejillas[p] @ plantilla))


def upside_down_sheets(boundaries: list[int], total_pages: int, page_darkness) -> list[int]:
    """Answer-sheet fronts scanned upside down: the printed header is at the
    bottom -- FRONT_HEADER_SHARE of its ink there, turned, and more than at
    the top. Sheets without a printed header can't be told (empty list)."""
    cobertura = _header_coverage(boundaries, total_pages, page_darkness)
    if cobertura is None:
        return []
    return sorted(p for p, (derecha, girada) in cobertura.items()
                  if girada >= FRONT_HEADER_SHARE and girada > derecha)


def kinds_with_originals(kinds: dict[int, str], boundaries: list[int], matches: dict,
                         files: list[str]) -> dict[int, str]:
    """`kinds` (by print), with every page matched to an original page
    (core/originals.PageMatch) given that page's statement kind -- except
    covers: a split page matched to a model's first page stays COVER.
    Identical prints in several originals (a formula page that is both page 2
    of each model's original and page 1 of the formula sheet) get one kind:
    preferably the original that isn't an exam model -- it's the formula
    sheet, and its name says so -- else the first in `files` order.
    Unmatched pages keep their kind (an unprinted cover back is still
    COVER_BACK; an unprinted statement back: with_statement_kinds)."""
    resultado = dict(kinds)
    cortes = set(boundaries)
    modelos = {m.file for p in cortes if (m := matches.get(p)) is not None and m.page == 0}
    orden = {f: i for i, f in enumerate(files)}
    for p, m in matches.items():
        if p not in resultado:
            continue
        if p in cortes:
            continue  # a cover, whatever it matched
        copias = ((m.file, m.page), *m.copies)
        archivo, pagina = min(copias, key=lambda c: (c[0] in modelos, orden.get(c[0], len(orden))))
        resultado[p] = original_kind(archivo, pagina)
    return resultado


def _trim(d: np.ndarray, kind: str) -> np.ndarray:
    """A page's darkness (rendered without EDGE) trimmed to its kind's edge."""
    if kind != PageKind.SHEET_FRONT:
        return d
    h, w = d.shape
    extra = (FRONT_EDGE - EDGE) / (1 - 2 * EDGE)
    return d[int(h * extra):h - int(h * extra), int(w * extra):w - int(w * extra)]


def darkness(rgb: np.ndarray) -> np.ndarray:
    """Darkness (0-255, uint8) of an RGB page area. The answer sheets' light
    coloured grid is not ink; faint grey (pencil) is."""
    a = rgb.astype(np.int16)
    gris = a.mean(axis=2)
    saturacion = a.max(axis=2) - a.min(axis=2)
    oscuro = 255 - gris
    oscuro[(saturacion >= 40) & (gris >= 160)] = 0
    return oscuro.astype(np.uint8)


def _align(page: np.ndarray, template: np.ndarray) -> np.ndarray:
    """The page shifted so it best overlays the template (one global shift)."""
    h, w = template.shape
    if template[SHIFT:h - SHIFT, SHIFT:w - SHIFT].std() < 1:
        return page
    res = cv2.matchTemplate(page, template[SHIFT:h - SHIFT, SHIFT:w - SHIFT], cv2.TM_CCORR_NORMED)
    _, _, _, (x, y) = cv2.minMaxLoc(res)
    return np.roll(np.roll(page, SHIFT - y, axis=0), SHIFT - x, axis=1)


def _residual(page: np.ndarray, template: np.ndarray) -> np.ndarray:
    """page - template, each tile aligned on its own; the SHIFT-wide edges
    are left at 0."""
    h, w = template.shape
    resto = np.zeros_like(template)
    filas, columnas = TILES
    ys = np.linspace(SHIFT, h - SHIFT, filas + 1).astype(int)
    xs = np.linspace(SHIFT, w - SHIFT, columnas + 1).astype(int)
    for y0, y1 in zip(ys[:-1], ys[1:], strict=True):
        for x0, x1 in zip(xs[:-1], xs[1:], strict=True):
            trozo = template[y0:y1, x0:x1]
            ventana = page[y0 - SHIFT:y1 + SHIFT, x0 - SHIFT:x1 + SHIFT]
            if trozo.std() < 1:  # nothing printed to align on
                dy = dx = SHIFT
            else:
                _, _, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(ventana, trozo, cv2.TM_CCORR_NORMED))
            resto[y0:y1, x0:x1] = ventana[dy:dy + (y1 - y0), dx:dx + (x1 - x0)] - trozo
    return resto


def score_kind(pages: dict[int, np.ndarray], on_page=None) -> dict[int, float]:
    """Marks score of each page of ONE kind: the marked share of the area
    away from the kind's printed template. `pages`: page -> darkness;
    `on_page()` is called after each page is scored."""
    if not pages:
        return {}
    h = min(d.shape[0] for d in pages.values())
    w = min(d.shape[1] for d in pages.values())
    if h <= 2 * SHIFT + TILES[0] or w <= 2 * SHIFT + TILES[1]:
        return dict.fromkeys(pages, 1.0)  # too small to judge: written
    oscuras = {p: d[:h, :w].astype(np.float32) for p, d in pages.items()}
    if len(oscuras) >= MIN_PAGES_FOR_TEMPLATE:
        plantilla = np.median(list(oscuras.values()), axis=0).astype(np.float32)
        for _ in range(2):  # align to the median, then take the median of the aligned pages
            plantilla = np.median([_align(d, plantilla) for d in oscuras.values()], axis=0).astype(np.float32)
    else:
        plantilla = np.zeros((h, w), np.float32)
    impreso = cv2.dilate(
        (plantilla > PRINT_DARKNESS).astype(np.uint8), np.ones((PRINT_WIDENING, PRINT_WIDENING), np.uint8)
    ).astype(bool)
    libre = ~impreso[SHIFT:-SHIFT, SHIFT:-SHIFT]
    area = max(int(libre.sum()), 1)
    puntos = {}
    for p, d in oscuras.items():
        puntos[p] = float(((_residual(d, plantilla)[SHIFT:-SHIFT, SHIFT:-SHIFT] > MARK_DARKNESS) & libre).sum() / area)
        if on_page is not None:
            on_page()
    return puntos


def score_pages(
    boundaries: list[int], total_pages: int, page_darkness, on_progress=None, *,
    matches: dict | None = None, files: Sequence[str] = (), statement_fronts: Mapping[int, str] = {},  # noqa: B006
    previous: tuple[Mapping[int, str], Mapping[int, float]] | None = None,
) -> tuple[dict[int, str], dict[int, float]]:
    """Every page's kind (by print, page_kinds_by_print; with the originals'
    `matches`, by the page each was printed from, kinds_with_originals;
    without, the statement's fronts found by look, `statement_fronts`; the
    statement's unprinted backs, with_statement_kinds) and every non-cover
    page's score, kind by kind. `page_darkness(p)` gives a page's darkness
    array (PdfSource.darkness); `on_progress(done, total)` reports pages
    scored. `previous`: the (kinds, scores) of these splits before a
    kind changed -- a kind with the same pages keeps its scores."""
    kinds: dict[int, str] = dict(page_kinds_by_print(boundaries, total_pages, page_darkness))
    if matches:
        kinds = kinds_with_originals(kinds, boundaries, matches, list(files))
    kinds = with_statement_kinds(kinds, boundaries, statement_fronts)
    antes: dict[str, set[int]] = {}
    if previous is not None:
        for p, k in previous[0].items():
            antes.setdefault(k, set()).add(p)
    total = sum(k != PageKind.COVER for k in kinds.values())
    hechas = 0

    def una_mas():
        nonlocal hechas
        hechas += 1
        if on_progress is not None:
            on_progress(hechas, total)

    scores: dict[int, float] = {}
    enunciado = list(dict.fromkeys(k for _, k in sorted(kinds.items()) if is_statement_kind(k)))
    for kind in (*enunciado, *SHEET_KINDS):
        paginas = {p for p, k in kinds.items() if k == kind}
        if previous is not None and antes.get(kind) == paginas and paginas <= previous[1].keys():
            scores.update({p: previous[1][p] for p in paginas})
            for _ in paginas:
                una_mas()
            continue
        scores.update(score_kind({p: _trim(page_darkness(p), kind) for p in paginas}, una_mas))
    return kinds, scores


@dataclass(frozen=True)
class Candidate:
    """A page offered for removal on the review screen."""

    page: int
    kind: str
    mark_class: MarkClass
    remove: bool
    decided: bool  # the user chose for this page (a doubtful one stops being "to review")
    score: float = 0.0  # its marks score (mark_class's input): how much is written


class BlankPages:
    """Which pages to leave out, for one set of splits: the measured scores,
    the options the user enabled, and the user's choices on the review
    screen. A new set of splits needs a new BlankPages (kinds and templates
    change), which takes over the choices that still hold (keep_choices)."""

    def __init__(self, boundaries: list[int], total_pages: int, scores: dict[int, float], *,
                 statement: bool, sheets: bool, kinds: dict[int, str] | None = None,
                 statement_fronts: Mapping[int, str] | None = None):
        """`kinds`: as score_pages found them (by print); by position if
        not given. `statement_fronts`: what score_pages was given (the
        statement found by look), kept to tell when it changed."""
        self.boundaries = list(boundaries)
        self.statement_fronts = dict(statement_fronts or {})
        self.total_pages = total_pages
        self.statement = statement
        self.sheets = sheets
        self._kinds: dict[int, str] = dict(kinds if kinds is not None else page_kinds(boundaries, total_pages))
        self._scores = scores
        self._classes = {p: mark_class(s) for p, s in scores.items()}
        # The user's choice per page, one by one or all at once ("Mantener
        # todas / Quitar todas"): decided either way.
        self._choices: dict[int, bool] = {}
        self._kind_choices: dict[str, bool] = {}
        # Covers are kept unless the user removes them all -- an explicit
        # choice: they carry the student's name and grade.
        self._covers_removed = False
        # Statement kinds whose choice came from the previous PDF of the
        # session (carry_kind_choices), until "back to the proposal".
        self._carried: set[str] = set()

    # -- what's on offer ----------------------------------------------------

    def statement_kinds(self) -> list[str]:
        """Statement page kinds present in this document, in page order
        (empty unless the statement option is on)."""
        if not self.statement:
            return []
        return list(dict.fromkeys(k for _, k in sorted(self._kinds.items()) if is_statement_kind(k)))

    def kinds(self) -> dict[int, str]:
        return dict(self._kinds)

    def scores(self) -> dict[int, float]:
        return dict(self._scores)

    def pages_of(self, kind: str) -> list[int]:
        return sorted(p for p, k in self._kinds.items() if k == kind)

    def marked_share(self, kind: str) -> float:
        """Share of this kind's pages with marks (doubtful or written)."""
        paginas = self.pages_of(kind)
        if not paginas:
            return 0.0
        return sum(self._classes.get(p) != MarkClass.BLANK for p in paginas) / len(paginas)

    def suggested_kind_removal(self, kind: str) -> bool:
        return self.marked_share(kind) <= STATEMENT_MARKED_SHARE

    def kind_removed(self, kind: str) -> bool:
        return self._kind_choices.get(kind, self.suggested_kind_removal(kind))

    def candidates(self) -> list[Candidate]:
        """Blank and doubtful pages of the enabled kinds -- what the review
        screen shows (written pages are kept and not shown). A statement
        kind the user keeps offers no pages."""
        tipos: set[str] = set(SHEET_KINDS) if self.sheets else set()
        tipos |= {k for k in self.statement_kinds() if self.kind_removed(k)}
        return [
            Candidate(p, k, self._classes[p], self._removes(p), p in self._choices, self._scores[p])
            for p, k in sorted(self._kinds.items())
            if k in tipos and self._classes.get(p) in (MarkClass.BLANK, MarkClass.DOUBTFUL)
        ]

    def covers_removed(self) -> bool:
        return self.statement and self._covers_removed

    def removed_pages(self) -> set[int]:
        quitadas = {c.page for c in self.candidates() if c.remove}
        if self.covers_removed():
            quitadas |= set(self.pages_of(PageKind.COVER))
        return quitadas

    # -- the user's choices -------------------------------------------------

    def set_page(self, page: int, remove: bool) -> None:
        if page not in {c.page for c in self.candidates()}:
            raise ValueError(f"La página {page + 1} no se puede quitar.")
        self._choices[page] = remove

    def set_pages(self, pages: list[int], remove: bool) -> None:
        """Several pages at once ("Mantener todas / Quitar todas"): decided,
        like a click on each -- the user chose with the pages in front of
        them; one's own switch still changes it after."""
        ofrecidas = {c.page for c in self.candidates()}
        if fuera := [p for p in pages if p not in ofrecidas]:
            raise ValueError(f"La página {fuera[0] + 1} no se puede quitar.")
        for p in pages:
            self._choices[p] = remove

    def choices_snapshot(self) -> tuple:
        """The user's choices, copied, for undo (restore_choices)."""
        return dict(self._choices), dict(self._kind_choices), self._covers_removed, set(self._carried)

    def restore_choices(self, snapshot: tuple) -> None:
        choices, kinds, covers, carried = snapshot
        self._choices, self._kind_choices = dict(choices), dict(kinds)
        self._covers_removed = covers
        self._carried = set(carried)

    def choices(self) -> tuple[dict[int, bool], dict[str, bool]]:
        """What the user decided: page -> remove, and statement kind ->
        remove (the covers' only when removed)."""
        clases = dict(self._kind_choices)
        if self._covers_removed:
            clases[PageKind.COVER] = True
        return dict(self._choices), clases

    def proposes_removal(self, page: int) -> bool:
        """Aurora's proposal for a page: only a surely blank one goes."""
        return self._classes.get(page) == MarkClass.BLANK

    def kind_choices(self) -> dict[str, bool]:
        """The user's own keep/remove choice for each statement kind they
        decided (the rest follow the suggestion)."""
        return {k: v for k, v in self._kind_choices.items() if k in self.statement_kinds()}

    def carry_kind_choices(self, previous: Mapping[str, bool]) -> None:
        """Starts from the statement choices made on the previous PDF of
        the session (the next group of the same exam): each kind present
        here that was decided there. Kinds are named after the original's
        file and page (or the cover's back without originals), so the same
        name is the same printed page. Never the covers: they carry the
        student's name and grade, and removing them is asked every time."""
        for k in self.statement_kinds():
            if k in previous:
                self._kind_choices[k] = bool(previous[k])
                self._carried.add(k)

    def _exam_of(self, page: int) -> tuple[int, int] | None:
        """The [first, last) pages of the exam `page` is in."""
        k = bisect_right(self.boundaries, page)
        return (self.boundaries[k - 1], [*self.boundaries, self.total_pages][k]) if k else None

    def keep_choices(self, previous: "BlankPages") -> None:
        """The user's choices on the review this one replaces (the splits or
        a model changed) that still hold: a page's, when its exam has the
        same pages and it's still the same kind of page, blank or doubtful;
        a whole kind's, when the kind is still there (it was never one
        exam's); the covers'."""
        ofrecibles = (MarkClass.BLANK, MarkClass.DOUBTFUL)
        self._choices = {p: v for p, v in previous._choices.items()
                         if self._exam_of(p) == previous._exam_of(p) and self._kinds.get(p) == previous._kinds.get(p)
                         and self._classes.get(p) in ofrecibles}
        presentes = set(self.statement_kinds())
        elegidas = {k: v for k, v in previous._kind_choices.items() if k in presentes}
        self._kind_choices.update(elegidas)
        self._carried = (self._carried - elegidas.keys()) | (previous._carried & presentes)
        self._covers_removed = previous._covers_removed

    def carried_kinds(self) -> bool:
        """Whether some statement choice came from the previous PDF."""
        return bool(self._carried)

    def set_kind(self, kind: str, remove: bool) -> None:
        if kind == PageKind.COVER and self.statement:
            self._covers_removed = remove
            return
        if kind not in self.statement_kinds():
            raise ValueError(f"Tipo de página desconocido: {kind}.")
        self._kind_choices[kind] = remove

    def remove_none(self) -> None:
        """'No quitar ninguna': every offered page kept, every statement kind
        kept -- as the user's own choice."""
        for c in self.candidates():
            self._choices[c.page] = False
        for k in self.statement_kinds():
            self._kind_choices[k] = False
        self._covers_removed = False

    def restore(self) -> None:
        """Back to the proposal."""
        self._choices.clear()
        self._kind_choices.clear()
        self._carried.clear()
        self._covers_removed = False

    def _removes(self, page: int) -> bool:
        return self._choices.get(page, self.proposes_removal(page))
