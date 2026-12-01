"""The exam's original PDFs (optional: one per exam model) and other
printed sheets handed in with it (a formula sheet...): each scanned page
matched to the original page it was printed from. Gives each exam's
model (one ZIP per model), each page's printed origin (the cleaning
step) and pages printed upside down. (The reference cover for splitting
is picked in boundary_detector, from the originals' first pages.)

Two stages,
on darkness arrays (PdfSource.darkness, 60 dpi) of both the scan and the
originals: a cheap screen on every page -- its ink on a coarse grid over
the whole page, cosine against each original page's, both ways round --
then, only for the original pages the screen lets through, a full
comparison at half resolution: the original registered onto the page
(affine, ECC), the share of its print present on the page ("coverage")
and the share of the page's ink it leaves unexplained. Among originals
that match (two models of one exam), the best coverage minus unexplained
ink wins: the handwriting is the same for both, so the difference is the
print. On the test stacks: no page matched wrongly or missed, two
models of one exam told apart, 2.5-10 ms per page.

Pure numpy/OpenCV on arrays: rendering is PdfSource's job.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from .blank_pages import PRINT_DARKNESS

GRID = (24, 34)
"""Columns x rows of the screen's ink grid (A4 proportions, ~8.5 mm cells)."""

SCREEN = 0.4
"""Grid similarity from which an original page goes to the full
comparison. Real matches 0.49+, other pages 0.48 at most on the test
stacks: a page passing it that isn't a match is rejected by the comparison."""

COVERAGE = 0.6
"""Share of an original page's print that must be on the scanned page for
a match. Real matches 0.94+, everything else under 0.45."""

SCALE = 0.5
"""The full comparison runs at half the darkness' resolution (30 dpi)."""

TOLERANCE = 3
"""Pixels (at SCALE) the page's ink is widened by: scan scale and skew
left over after registration."""

SAME_PRINT = 0.01
"""Score difference (_score) under which two matching original pages are
copies of the same print (a formula page that is both page 2 of the
exam's original and page 1 of the formula sheet), not two models (theirs
differ by 0.03 at least on the test stacks)."""

BOX_SCALE_RANGE = (0.8, 1.2)
"""Scans shrunk or grown by up to this much get a box-based registration
start (a test stack had covers scanned at ~90%)."""


@dataclass(frozen=True)
class PageMatch:
    """A scanned page's printed origin: page `page` (0-indexed) of the
    original named `file`, matched upside down when `turned`."""

    file: str
    page: int
    turned: bool
    coverage: float
    unexplained: float
    copies: tuple[tuple[str, int], ...] = ()
    """Other original pages, (file, 0-indexed page), holding the same print
    (SAME_PRINT)."""


def _grid(d: np.ndarray) -> np.ndarray:
    g = np.asarray(cv2.resize((d > PRINT_DARKNESS).astype(np.float32), GRID, interpolation=cv2.INTER_AREA),
                   dtype=np.float32).ravel()
    g = g - np.float32(g.mean())
    norma = float(np.linalg.norm(g))
    return g / norma if norma > 1e-6 else g


def _ink_box(d: np.ndarray):
    """The ink's bounding box, ignoring the outermost 1% of ink pixels at
    each end (specks, scanner edges); None for a blank page."""
    ys, xs = np.nonzero(d > PRINT_DARKNESS)
    if len(xs) < 50:
        return None
    return np.percentile(xs, 1), np.percentile(ys, 1), np.percentile(xs, 99), np.percentile(ys, 99)


def _box_start(page: np.ndarray, ref: np.ndarray) -> np.ndarray | None:
    """A starting affine mapping the original's ink box onto the page's
    (one scale for both axes: paper isn't stretched), or None when the
    boxes don't look like the same page at a plausible scale."""
    a, b = _ink_box(ref), _ink_box(page)
    if a is None or b is None:
        return None
    escala = float(np.sqrt(((b[2] - b[0]) * (b[3] - b[1])) / max((a[2] - a[0]) * (a[3] - a[1]), 1)))
    if not BOX_SCALE_RANGE[0] <= escala <= BOX_SCALE_RANGE[1]:
        return None
    cx_a, cy_a, cx_b, cy_b = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return np.array([[escala, 0, cx_b - escala * cx_a], [0, escala, cy_b - escala * cy_a]], dtype=np.float32)


COARSE = 0.25
"""Registration first runs at this fraction of the comparison's size, then
refines: one pass alone locked onto the wrong line on pages of evenly
spaced text in a scan shrunk to 93% (tests/test_originals.py)."""


def _ecc(ref: np.ndarray, page: np.ndarray, matriz: np.ndarray, sigma: float) -> np.ndarray:
    try:
        plantilla = np.asarray(cv2.GaussianBlur(ref, (0, 0), sigma), dtype=np.float32)
        imagen = np.asarray(cv2.GaussianBlur(page, (0, 0), sigma), dtype=np.float32)
        # No mask (None): OpenCV accepts it, its type stubs don't.
        _, matriz = cv2.findTransformECC(  # type: ignore[call-overload]
            plantilla, imagen, matriz, cv2.MOTION_AFFINE,
            (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-5), None, 1,
        )
    except cv2.error:
        pass  # didn't converge: keep what there is
    return matriz


def _register(page: np.ndarray, ref: np.ndarray, start: np.ndarray) -> np.ndarray:
    """The original warped onto the page: affine by ECC on blurred images
    from `start`, coarse to fine."""
    h, w = page.shape
    peq = lambda a: cv2.resize(a, None, fx=COARSE, fy=COARSE, interpolation=cv2.INTER_AREA)  # noqa: E731
    matriz = start.copy()
    matriz[:, 2] *= COARSE
    matriz = _ecc(peq(ref), peq(page), matriz, 1.5)
    matriz[:, 2] /= COARSE
    matriz = _ecc(ref, page, matriz, 2)
    return cv2.warpAffine(ref, matriz, (w, h), flags=cv2.INTER_LINEAR)


def _compare(page: np.ndarray, ref: np.ndarray) -> tuple[float, float]:
    """(coverage, unexplained ink) of an original page on a scanned page,
    both at SCALE. Two registration starts -- no change (best when
    handwriting in a margin stretches the ink box), then the ink boxes
    matched (scans shrunk or grown) only if the first falls short."""
    nucleo = np.ones((TOLERANCE, TOLERANCE), np.uint8)
    tinta = page > PRINT_DARKNESS
    ancha = cv2.dilate(tinta.astype(np.uint8), nucleo).astype(bool)
    mejor = (0.0, 1.0)
    for inicio in (np.eye(2, 3, dtype=np.float32), None):
        if inicio is None:
            if mejor[0] >= COVERAGE:
                break
            inicio = _box_start(page, ref)
            if inicio is None:
                break
        impreso = _register(page, ref, inicio) > PRINT_DARKNESS
        if not impreso.any():
            continue
        explicada = tinta & cv2.dilate(impreso.astype(np.uint8), nucleo).astype(bool)
        par = (float((ancha & impreso).sum() / impreso.sum()), float(1 - explicada.sum() / max(int(tinta.sum()), 1)))
        if par[0] > mejor[0]:
            mejor = par
    return mejor


def _small(d: np.ndarray, shape: tuple[int, int] | None = None) -> np.ndarray:
    """A darkness array as float32 at SCALE (first resized to `shape`, the
    scanned page's, for an original of a slightly different size)."""
    a: np.ndarray = d.astype(np.float32)
    if shape is not None and a.shape != shape:
        a = cv2.resize(a, (shape[1], shape[0]), interpolation=cv2.INTER_AREA)
    return cv2.resize(a, None, fx=SCALE, fy=SCALE, interpolation=cv2.INTER_AREA)


class Originals:
    """The original pages, ready to match scanned pages against. `pages`:
    (file name, 0-indexed page) -> darkness array, in the originals' order."""

    def __init__(self, pages: dict[tuple[str, int], np.ndarray]):
        self._pages = {clave: d for clave, d in pages.items() if (d > PRINT_DARKNESS).sum() >= 50}
        self._grids = {clave: _grid(d) for clave, d in self._pages.items()}
        self._grids_turned = {clave: _grid(d[::-1, ::-1]) for clave, d in self._pages.items()}
        self.files: list[str] = list(dict.fromkeys(f for f, _ in pages))

    def match(self, page: np.ndarray) -> PageMatch | None:
        """The original page this scanned page (its darkness) was printed
        from, or None."""
        g = _grid(page)
        candidatos = sorted(
            ((float(g @ r), clave, girada)
             for girada, rejillas in ((False, self._grids), (True, self._grids_turned))
             for clave, r in rejillas.items()),
            reverse=True,
        )
        pequena = _small(page)
        hechos = []
        for parecido, (archivo, numero), girada in candidatos:
            if parecido < SCREEN:
                break
            ref = self._pages[(archivo, numero)]
            ref = _small(ref[::-1, ::-1] if girada else ref, page.shape)
            cobertura, sobra = _compare(pequena, ref)
            if cobertura >= COVERAGE:
                hechos.append(PageMatch(archivo, numero, girada, round(cobertura, 3), round(sobra, 3)))
        if not hechos:
            return None
        mejor = max(hechos, key=_score)
        copias = tuple(dict.fromkeys(
            (m.file, m.page) for m in hechos if m.file != mejor.file and _score(mejor) - _score(m) < SAME_PRINT
        ))
        return PageMatch(mejor.file, mejor.page, mejor.turned, mejor.coverage, mejor.unexplained, copias)


def _score(m: PageMatch) -> float:
    """How well an original explains a page: its print present, minus the
    page's ink it doesn't account for. Both tell two models apart -- on set
    01 both did; on a synthetic pair differing in one word per line, only
    the coverage did -- so neither alone decides."""
    return m.coverage - m.unexplained


def model_files(boundaries: list[int], matches: dict[int, PageMatch]) -> list[str]:
    """The originals that are exam models: those whose first page matched
    an exam's cover, in order of first appearance. The others (a formula
    sheet, say) only match pages after a cover."""
    return list(dict.fromkeys(
        m.file for p in sorted(boundaries) if (m := matches.get(p)) is not None and m.page == 0
    ))


def exam_models(boundaries: list[int], matches: dict[int, PageMatch]) -> dict[int, str | None]:
    """Each exam's model (by its start page): the original its cover
    matched, or None when the cover matched none."""
    return {
        p: (m.file if (m := matches.get(p)) is not None and m.page == 0 else None)
        for p in boundaries
    }


def unused_files(files: list[str], matches: dict[int, PageMatch]) -> list[str]:
    """Originals no scanned page matched (a formula sheet nobody handed in,
    or the wrong file)."""
    usados = {f for m in matches.values() for f in (m.file, *(c for c, _ in m.copies))}
    return [f for f in files if f not in usados]
