"""Scores candidate name parts directly against handwriting lines with the
OCR recogniser's own character probabilities ("word spotting"), instead of
fuzzy-matching its free reading -- used by name_reader.NameReader.

For a line and a name part ("carlos"), the score is how much less likely
the line becomes if it must contain that part somewhere: the best CTC path
through "anything, the part, anything" against the recogniser's free best
path, per letter, as 0..100 (100: the free reading already contains it).
Any case or accent of a letter counts as that letter. On the test stacks
this read 110 of 112 names right, with far fewer doubtful picks than
fuzzy-matching OCR's free reading.

The recogniser is PP-OCRv5's Latin model, the same file the OCR engine
uses (boundary_detector.OCR_MODELS), run here by hand on each line's crop.
"""

import unicodedata
from collections.abc import Callable, Hashable
from pathlib import Path
from typing import Any

import numpy as np

LETTERS = "abcdefghijklmnopqrstuvwxyz"
REC_HEIGHT = 48  # PP-OCR recogniser input height
_NEG = -1e9


def recogniser_path() -> Path:
    import rapidocr

    from .boundary_detector import OCR_MODELS

    return Path(rapidocr.__file__).parent / "models" / OCR_MODELS[1]


class CtcLineScorer:
    """`page_image(page)` gives the page's header band as an image array
    (the same pixels detection read: RGB, i.e. red and blue swapped for the
    recogniser); line boxes are page fractions with y over the band's
    `height_fraction` of the page height scaled to the whole page."""

    def __init__(self, page_image: Callable[[int], np.ndarray], height_fraction: float, model_path=None,
                 recall: Callable[[Hashable, int, Callable], Any] | None = None):
        """`recall(what, page, compute)`: remembers what's worked out from a
        page (PdfSource.recall); without it nothing is."""
        import onnxruntime as ort

        self._page_image = page_image
        self.recall = recall or (lambda _what, _page, compute: compute())
        self._fraction = height_fraction
        from .boundary_detector import session_options

        self._session = ort.InferenceSession(str(model_path or recogniser_path()), sess_options=session_options(),
                                             providers=["CPUExecutionProvider"])
        characters = self._session.get_modelmeta().custom_metadata_map["character"].split("\n")
        outputs = self._session.get_outputs()[0].shape[-1]
        # PaddleOCR CTC classes: blank first; some models add a space last.
        classes = ["<blank>", *characters] + [" "] * (outputs - len(characters) - 1)
        self.classes = classes  # the recogniser's output classes, blank first (core/problems.py decodes digits)
        self._letters = np.zeros((len(LETTERS), len(classes)), dtype=np.float32)
        for k, c in enumerate(classes):
            base = unicodedata.normalize("NFKD", c).encode("ascii", "ignore").decode().lower()
            if len(c) == 1 and len(base) == 1 and base in LETTERS:
                self._letters[LETTERS.index(base), k] = 1

    def score(self, page: int, boxes: list[tuple], parts: list[str]) -> np.ndarray:
        """lines x parts scores (0..100) for these line boxes of one page."""
        if not boxes or not parts:
            return np.zeros((len(boxes), len(parts)))
        # What the recogniser saw, whatever the names: another table scores
        # the same lines without reading them again.
        lines = self.recall(("name lines", tuple(tuple(b) for b in boxes)), page, lambda: self._read(page, boxes))
        idx, lengths = _part_indices(parts)
        result = np.zeros((len(boxes), len(parts)))
        for i, logs in enumerate(lines):
            if logs is not None:
                result[i] = _spot_logs(logs, idx, lengths)
        return result

    def _read(self, page: int, boxes: list[tuple]) -> list[tuple | None]:
        """Each line's log-probabilities per frame, all _spot_logs needs of the
        recogniser's output (a few KB instead of every class); None: a box
        too small to read."""
        imagen = self._page_image(page)
        crops = [self._crop(imagen, b) for b in boxes]
        probs = iter(self._recognise([c for c in crops if c is not None]))
        return [None if c is None else _logs(next(probs), self._letters) for c in crops]

    def band(self, page: int) -> np.ndarray:
        """The page's header band, as detection read it."""
        return self._page_image(page)

    def crop(self, imagen, box) -> np.ndarray | None:
        """A box (page fractions) of a band from `band()`, with a margin."""
        return self._crop(imagen, box)

    def probabilities(self, crops: list[np.ndarray]) -> list[np.ndarray]:
        """Each crop's frames x classes probabilities (classes: `classes`)."""
        return self._recognise(crops)

    def _crop(self, imagen, box):
        alto, ancho = imagen.shape[:2]
        x0, y0, x1, y1 = box
        margen = 0.15 * (y1 - y0)
        f0 = int(max(0, (y0 - margen) / self._fraction * alto))
        f1 = int(min(alto, (y1 + margen) / self._fraction * alto))
        c0, c1 = int(max(0, x0 * ancho - 4)), int(min(ancho, x1 * ancho + 4))
        if f1 - f0 < 4 or c1 - c0 < 4:
            return None
        return imagen[f0:f1, c0:c1]

    def _recognise(self, crops: list[np.ndarray]) -> list[np.ndarray]:
        """Per crop, its frames x classes probabilities -- one batch per
        page (padded to the widest crop, as PaddleOCR does)."""
        import cv2

        if not crops:
            return []
        anchos = [max(16, int(np.ceil(REC_HEIGHT * c.shape[1] / c.shape[0]))) for c in crops]
        lote = np.zeros((len(crops), 3, REC_HEIGHT, max(anchos)), dtype=np.float32)
        for i, (c, w) in enumerate(zip(crops, anchos, strict=True)):
            x = cv2.resize(c, (w, REC_HEIGHT)).astype(np.float32) / 255.0
            lote[i, :, :, :w] = ((x - 0.5) / 0.5).transpose(2, 0, 1)
        salida = self._session.run(None, {self._session.get_inputs()[0].name: lote})[0]
        # frames per crop, in proportion to its own width (padding excluded)
        total = salida.shape[1]
        return [salida[i, : max(1, int(round(total * w / max(anchos))))] for i, w in enumerate(anchos)]


def _part_indices(parts: list[str]):
    lengths = [len(p) for p in parts]
    idx = np.full((len(parts), max(lengths)), -1)
    for k, p in enumerate(parts):
        idx[k, : len(p)] = [LETTERS.index(c) if c in LETTERS else 0 for c in p]
    return idx, lengths


def _logs(probs: np.ndarray, letters: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """A line's frames x classes probabilities as logs per frame: of each
    letter (any case or accent), of blank, of the best class."""
    return (np.log(np.clip(probs @ letters.T, 1e-12, 1)), np.log(np.clip(probs[:, 0], 1e-12, 1)),
            np.log(np.clip(probs.max(axis=1), 1e-12, 1)))


def _spot(probs: np.ndarray, letters: np.ndarray, idx: np.ndarray, lengths: list[int]) -> np.ndarray:
    """_spot_logs from the recogniser's own output."""
    return _spot_logs(_logs(probs, letters), idx, lengths)


def _spot_logs(logs: tuple[np.ndarray, np.ndarray, np.ndarray], idx: np.ndarray, lengths: list[int]) -> np.ndarray:
    """Every part's score in one line (its _logs): Viterbi over "anything,
    part, anything" vs. the free best path, vectorised over parts."""
    log_letter, log_blank, log_free = logs
    n, lmax = idx.shape
    s = 2 * lmax + 1  # blank, l1, blank, l2, ..., blank
    label = np.full((n, s), -1)
    label[:, 1::2] = idx
    valid = np.zeros((n, s), dtype=bool)
    for p, length in enumerate(lengths):
        valid[p, : 2 * length + 1] = True
    skip = np.zeros((n, s), dtype=bool)  # letter -> next letter over the blank, if different
    skip[:, 3::2] = (idx[:, 1:] != idx[:, :-1]) & (idx[:, 1:] >= 0)
    end_blank, end_letter = 2 * np.array(lengths), 2 * np.array(lengths) - 1
    rows = np.arange(n)
    before, ctc, after = 0.0, np.full((n, s), _NEG), np.full(n, _NEG)
    for t in range(len(log_free)):
        emit = np.where(label >= 0, log_letter[t][np.clip(label, 0, None)], log_blank[t])
        emit = np.where(valid, emit, _NEG)
        new = ctc.copy()
        new[:, 1:] = np.maximum(new[:, 1:], ctc[:, :-1])
        new[:, 2:] = np.where(skip[:, 2:], np.maximum(new[:, 2:], ctc[:, :-2]), new[:, 2:])
        new[:, 0] = np.maximum(new[:, 0], before)
        new[:, 1] = np.maximum(new[:, 1], before)
        new = new + emit
        after = np.maximum(after, np.maximum(ctc[rows, end_blank], ctc[rows, end_letter])) + log_free[t]
        before = before + log_free[t]
        ctc = new
    best = np.maximum(after, np.maximum(ctc[rows, end_blank], ctc[rows, end_letter]))
    return 100 * np.exp((best - log_free.sum()) / np.maximum(np.array(lengths), 1))
