"""Telling covers from the other odd pages by their look alone -- no OCR,
no keyword. A scan normally starts with a cover, and covers look alike
(the printed statement, boxes, logo) while answer sheets look different,
so each odd page as a whole is compared with a cover's: page 1's, or with
the exam's originals the scanned page most like the original's first
page (picked in boundary_detector).

Used two ways: as the splits themselves (the only way since keyword
splits were dropped, 2026-11-26), and as the splits screen's second
opinion once the user edits them -- a split that doesn't look like a
cover, or a cover-like page without one, is shown amber for a look.

The whole page, not the header band OCR reads: a statement of two sheets
prints the cover's header on its third page too, which the band alone took
for a cover (0.88-0.92). Measured on real exam stacks' confirmed splits,
whole pages at 50 dpi: covers 0.91-1.00 similar to the reference, a
statement's later page at most 0.59, every other odd page at most 0.41 --
the thresholds below sit inside that gap (tests/test_cover_look.py checks
it stays so). Pure numpy and OpenCV on pixel arrays: no I/O.
"""

import numpy as np

# The page's look as a small grid of ink (~A4 shape; a band of the page
# keeps its share of the rows), lightly blurred: absorbs scan shift and
# handwriting detail, keeps the printed layout.
GRID_WIDTH = 40
GRID_HEIGHT_PER_PAGE = 56

COVER = 0.75
"""Similarity to the reference from which a page counts as a cover
(splitting by look): inside the measured gap (0.59-0.91)."""

SURELY_COVER = 0.85
SURELY_NOT_COVER = 0.6
"""Between these the look is doubtful: such a page gets a second look
whether or not it is a split."""


def fingerprint(pixels: np.ndarray, height_fraction: float) -> np.ndarray:
    """A page's look, or a band's: `pixels` grey (H x W) or colour (H x W x 3,
    either channel order -- channels are averaged), `height_fraction` the
    share of the page they cover (1.0: the whole page). Unit-length vector, centred: cosine
    similarity is then a dot product. A blank band gives zeros."""
    import cv2

    gris = pixels.astype(np.float32)
    if gris.ndim == 3:
        gris = gris.mean(axis=2)
    tinta = 1.0 - gris / 255.0
    filas = max(8, round(GRID_HEIGHT_PER_PAGE * height_fraction))
    rejilla = cv2.resize(tinta, (GRID_WIDTH, filas), interpolation=cv2.INTER_AREA)
    v = cv2.GaussianBlur(rejilla, (3, 3), 0).ravel().astype(np.float32)
    v = v - v.mean()
    norma = float(np.linalg.norm(v))
    return v / norma if norma > 1e-6 else np.zeros_like(v)


ORIGINAL_MATCH = 0.55
"""Similarity from which a scanned page is taken for the exam original's
cover. The clean original looks less like the scans than they look like
each other (whole pages: covers 0.78-0.94, other pages 0.55 at most on the
test stacks), so it only picks the reference: the scanned page most like it."""


def similarities(fingerprints: dict[int, np.ndarray], anchors: list[np.ndarray] | None = None) -> dict[int, float]:
    """Each page's similarity to the look of a cover, from -1 to 1: the
    best over `anchors`, by default the first page's (a scan normally
    starts with a cover; then it scores 1)."""
    if not fingerprints:
        return {}
    anclas = anchors if anchors else [fingerprints[min(fingerprints)]]
    return {p: round(max(float(v @ a) for a in anclas), 4) for p, v in fingerprints.items()}


CONSENSUS_MIN_COVERS = 3
"""Covers needed before their median replaces a single reference look."""


def consensus(fingerprints: dict[int, np.ndarray], covers: list[int], anchors: list[np.ndarray]) -> list[np.ndarray]:
    """The reference looks taken from the covers themselves: each anchor replaced by the median look of the
    covers closest to it -- a cover with writing on it, or scanned a bit
    off, no longer sets the bar for all the others. An anchor with fewer
    than CONSENSUS_MIN_COVERS covers stays as it was. On a 31-exam test
    stack: with page 1 alone 4 real covers fell in the doubtful band
    (lowest 0.80); with the median none did (lowest 0.91, any other page
    0.13 at most); the other test stacks were already clear and stay so."""
    if not anchors:
        return anchors
    grupos: list[list[np.ndarray]] = [[] for _ in anchors]
    for p in covers:
        if p in fingerprints:
            v = fingerprints[p]
            grupos[int(np.argmax([float(v @ a) for a in anchors]))].append(v)
    nuevas = []
    for ancla, grupo in zip(anchors, grupos, strict=True):
        if len(grupo) < CONSENSUS_MIN_COVERS:
            nuevas.append(ancla)
            continue
        m = np.median(np.stack(grupo), axis=0)
        m = m - m.mean()
        norma = float(np.linalg.norm(m))
        nuevas.append(m / norma if norma > 1e-6 else ancla)
    return nuevas


def covers(scores: dict[int, float], *, first_is_cover: bool = True) -> list[int]:
    """The splits by look: every page from COVER up, and the first page --
    unless the reference came from the exam's original (`first_is_cover`
    False): then the scan needn't start with a cover."""
    if not scores:
        return []
    primera = min(scores)
    return sorted(p for p, s in scores.items() if (first_is_cover and p == primera) or s >= COVER)


def kind(score: float) -> str:
    """"portada" (surely a cover), "dudosa" (in between) or "no"."""
    if score >= SURELY_COVER:
        return "portada"
    return "dudosa" if score >= SURELY_NOT_COVER else "no"
