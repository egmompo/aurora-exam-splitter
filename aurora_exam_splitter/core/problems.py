"""Splitting by problem: which problem each answer sheet holds, read from
the «Problema:» box and the answer's first lines, and decided per exam by a
model of how problems follow each other. Asked for on the upload screen;
nothing here runs otherwise.

The pieces, all pure (OCR lines and the recogniser's probabilities in,
readings out), but ProblemReader, which renders the box crops:

- **The problems** (`problem_set`, from the editor): each problem's
  names in the expected order (any of them read counts: «bonus» or
  «extra»), and the files they go to (several in one: «p3-p4»).
- **Readings per answer-sheet front** (odd pages after the statement):
  the box from its own tight crop (the handwriting found by colour or
  darkness, the printed lines removed), each list item scored against it
  like a name against a line (a digit with the letters a handwritten one
  is read as, a word letter by letter); the box as the free OCR read it
  (a digit written against the label, a list word); the answer's first
  line as a strict marker («Problema 3», «Ejercicio 2», «3)», «③», a list
  word; never «Tema N», a part's title); the first lines read loosely.
- **The block model** (`posteriors`): per exam, a front continues the
  previous problem or starts one not seen yet in that exam (the next in
  the list likeliest), a problem coming back is rare -- so problems handed
  in out of order raise nothing when they're read. Forward-backward over
  (problem, problems seen) gives each front's probability per problem;
  under SURE it's shown amber; under GUESS_MIN, or with nothing read, no
  problem is proposed at all («Sin problema»: to the «-otros» file).
- **Two problems on one sheet** (`two_problems`): the box and an explicit
  marker in the answer read different problems (the short «Cuestión»
  answered at the top of problem 1's sheet).
- **The statement's pages without the originals** (`statement_fronts`):
  the fronts at each exam's start that look alike in nearly every exam.

Measured on three test stacks (397 fronts labelled by eye): 297 fronts
sure and none wrong; 25% to look at (`doubt`), depending mostly on
whether the students fill the box. Weights and transitions fitted with
each stack held out in turn. The maths: docs/development/MATHEMATICAL_MODEL.md §8.
"""

import math
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from statistics import median
from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from .boundary_detector import OcrLine
    from .ctc_scorer import CtcLineScorer

# --- the problem list ------------------------------------------------------------

MAX_PROBLEMS = 12
"""More items than this is a typo («1-50»), not an exam."""


class ProblemListError(ValueError):
    """The list as typed can't be used; the message says why (Spanish: the
    upload screen shows it)."""


def _plain(text: str) -> str:
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


_NAME = re.compile(r"\d{1,2}|[^\W\d_][\w ]*")


@dataclass(frozen=True)
class ProblemSet:
    """The exam's problems as the editor gives them: each problem's names
    in the exam's order (the first names it: its pill, its file; any of
    them read in the box counts, «bonus» or «extra»), and the files they
    go to (each file's problems, by first name: several in one file are
    still read one by one, only the export joins them)."""

    names: tuple[tuple[str, ...], ...]
    files: tuple[tuple[str, ...], ...]

    @property
    def items(self) -> list[str]:
        return [n[0] for n in self.names]

    def names_of(self) -> dict[str, tuple[str, ...]]:
        return {n[0]: n for n in self.names}

    def file_of(self) -> dict[str, str]:
        """Each problem's file, named by the file's first problem."""
        return {item: f[0] for f in self.files for item in f}

    def suffixes(self) -> dict[str, str]:
        """Each file's ending: «p3», joined «p3-p4»."""
        return {f[0]: "-".join(file_suffix(i) for i in f) for f in self.files}

    def as_dict(self) -> dict:
        return {"nombres": [list(n) for n in self.names], "archivos": [list(f) for f in self.files]}


def one_file_each(items: Sequence[str]) -> ProblemSet:
    return ProblemSet(tuple((i,) for i in items), tuple((i,) for i in items))


def problem_set(names: object, files: object = None) -> ProblemSet:
    """The editor's problems checked: `names` each problem's names in
    order ([["1"], ["bonus", "extra"]]), `files` each file's problems by
    first name (None: each its own). Numbers from 1, words otherwise; no
    name twice (case and accents ignored)."""
    if not isinstance(names, list) or not all(isinstance(n, list) and n for n in names):
        raise ProblemListError("Faltan los problemas.")
    limpios: list[tuple[str, ...]] = []
    vistos: set[str] = set()
    for grupo in names:
        uno = []
        for nombre in grupo:
            if not isinstance(nombre, str) or not _NAME.fullmatch(nombre.strip()):
                raise ProblemListError(f"«{nombre}» no es un problema: usa un número o una palabra.")
            nombre = nombre.strip()
            if nombre.isdigit():
                if int(nombre) < 1:
                    raise ProblemListError("Los problemas se numeran desde el 1.")
                nombre = str(int(nombre))
            if _plain(nombre) in vistos:
                raise ProblemListError(f"«{nombre}» está repetido.")
            vistos.add(_plain(nombre))
            uno.append(nombre)
        limpios.append(tuple(uno))
    if len(limpios) > MAX_PROBLEMS:
        raise ProblemListError(f"Son {len(limpios)} problemas: como mucho, {MAX_PROBLEMS}.")
    items = [n[0] for n in limpios]
    if files is None:
        return ProblemSet(tuple(limpios), tuple((i,) for i in items))
    if not isinstance(files, list) or not all(isinstance(a, list) and a for a in files):
        raise ProblemListError("Faltan los archivos de los problemas.")
    normal = {_plain(i): i for i in items}
    archivos = [tuple(normal.get(_plain(str(x).strip()), str(x)) for x in a) for a in files]
    repartidos = [x for a in archivos for x in a]
    if sorted(repartidos) != sorted(items):
        raise ProblemListError("Cada problema tiene que ir en un archivo, y solo en uno.")
    orden = {item: k for k, item in enumerate(items)}
    archivos = sorted((tuple(sorted(a, key=orden.__getitem__)) for a in archivos), key=lambda a: orden[a[0]])
    return ProblemSet(tuple(limpios), tuple(archivos))


def file_suffix(item: str) -> str:
    """How a problem goes in a file name: "p3" for a number, the word
    without accents in lower case otherwise («Cuestión» -> "cuestion")."""
    if item.isdigit():
        return f"p{item}"
    return re.sub(r"[^a-z0-9]+", "-", _plain(item)).strip("-")


# --- reading the free OCR's text -------------------------------------------------

LABEL = re.compile(r"(?i)pro\w*ma\b")
LABEL_ALONE = re.compile(r"(?i)pro\w*ma\s*:?")

# Handwritten digits the free recogniser reads as letters (it isn't told
# it's a number): only applied where a number is expected.
_LOOKALIKES_TEXT = str.maketrans({
    "u": "4", "h": "4", "y": "4", "H": "4", "q": "4",
    "S": "5", "s": "5",
    "l": "1", "I": "1", "|": "1", "i": "1", "/": "1", "L": "1", "!": "1",
    "z": "2", "Z": "2",
    "o": "0", "O": "0",
    "g": "9",
})
_CIRCLED = {chr(0x2460 + i): str(i + 1) for i in range(9)}  # ①..⑨

WORD_SIMILARITY = 0.7
"""A token this alike a list word (case and accents ignored), whole or as
its start or end, is that word («LUDOBOr» -> ludobonus)."""


def word_in(text: str, words: Sequence[str]) -> str | None:
    """A list word in a free OCR text, or None."""
    planos = [(w, _plain(w)) for w in words]
    for token in re.findall(r"[a-z]{3,}", _plain(text)):
        for w, plano in planos:
            trozos = {token, token[: len(plano)], token[-len(plano):]}
            if max(SequenceMatcher(None, t, plano).ratio() for t in trozos) >= WORD_SIMILARITY:
                return w
    return None


def _digits(text: str) -> list[str]:
    texto = "".join(_CIRCLED.get(c, c) for c in text).translate(_LOOKALIKES_TEXT)
    return [d for d in re.findall(r"\d", texto) if d != "0"]


def template_label(lines_by_page: Mapping[int, Sequence["OcrLine"]]) -> tuple | None:
    """Where the answer sheets print «Problema:» (page fractions): the
    median of the label read alone -- a digit written against it is read
    as part of it, so one page's own label may run on."""
    cajas = [ln.box for lines in lines_by_page.values() for ln in lines if LABEL_ALONE.fullmatch(ln.text.strip())]
    if not cajas:
        return None
    return tuple(median(c[i] for c in cajas) for i in range(4))


ANY_LABEL = re.compile(r"(?i)^\W*(pro\w*ma|ejer\w*|pregun\w*|cuest\w*)\b\s*:?")


def label_found(lines_by_page: Mapping[int, Sequence["OcrLine"]]) -> bool:
    """Whether the answer sheets print a box for the problem: a «Problema»,
    «Ejercicio», «Pregunta» or «Cuestión» label in the header of any of
    these pages (a quick look at a few, on the upload screen). Without one
    only the answer's first lines tell the problem: more to look at."""
    return any(ANY_LABEL.match(ln.text) and ln.box[1] < HEADER_BOTTOM
               for lines in lines_by_page.values() for ln in lines)


def _own_label(lines: Sequence["OcrLine"]) -> "OcrLine | None":
    return next((ln for ln in lines if LABEL.match(ln.text)), None)


def free_box(lines: Sequence["OcrLine"], items: Sequence[str]) -> str | None:
    """The box as the free OCR read it: a list word or a digit in the label's
    line or right of it, same row."""
    etiqueta = _own_label(lines)
    if etiqueta is None:
        return None
    x0, y0, x1, y1 = etiqueta.box
    textos = [re.sub(r"(?i)^pro\w*ma\s*:?", "", etiqueta.text)] + [
        ln.text for ln in lines if ln is not etiqueta and ln.box[0] >= x1 - 0.01
        and min(y1, ln.box[3]) - max(y0, ln.box[1]) > 0.3 * (y1 - y0)]
    palabras = [w for w in items if not w.isdigit()]
    for t in textos:
        if (w := word_in(t, palabras)) is not None:
            return w
    numeros = [d for t in textos for d in _digits(t)]
    return numeros[0] if numeros and numeros[0] in items else None


HEADER_BOTTOM = 0.085
"""Page fraction below which the answer starts (the printed header ends ~0.07)."""
FIRST_LINES = 0.20
"""...and the first lines of the answer end."""

_MARKER = re.compile(
    r"(?i)^\s*[\[\(|]?\s*(?:(pro\w{0,8}|ej\w{0,8}|pr|p)\.?\s*)?(\d)\s*([\.\)\-:|\]]|$|\s+[a-z]\))")


def strict_start(lines: Sequence["OcrLine"], items: Sequence[str]) -> tuple[str, bool] | None:
    """The answer's first line only, from the left margin, read as a
    marker: (item, explicit) -- explicit for a word or «Problema/Ejercicio
    N», not for a bare «N)» (often a part's number). Never «Tema N»."""
    cuerpo = [ln for ln in lines if HEADER_BOTTOM < ln.box[1] < FIRST_LINES]
    if not cuerpo:
        return None
    arriba = min(ln.box[1] for ln in cuerpo)
    primera = min((ln for ln in cuerpo if ln.box[1] < arriba + 0.012), key=lambda ln: ln.box[0])
    if primera.box[0] > 0.25:
        return None
    texto = "".join(_CIRCLED.get(c, c) for c in primera.text).strip()
    if re.match(r"(?i)^\W*tem", texto):
        return None
    if (w := word_in(texto[:14], [i for i in items if not i.isdigit()])) is not None:
        return w, True
    m = _MARKER.match(texto)
    if m and m.group(2) in items and (m.group(1) or m.group(3) or primera.text[:1] in _CIRCLED):
        return m.group(2), bool(m.group(1)) and len(m.group(1)) > 1
    return None


_PREFIX = re.compile(r"(?i)^\s*[\[\(]?\s*(p\w{0,9}|ej\w{0,8}|cuesti\w*|pr)\.?\s*(\S{1,2})")
_START = re.compile(r"^\s*[\[\(]?\s*(\S)\s*[\.\)\-\]\|,:]")


def loose_start(lines: Sequence["OcrLine"], items: Sequence[str]) -> str | None:
    """The answer's first three lines read loosely (weak evidence: a stray
    digit from the maths is sometimes taken): a list word, a leading digit,
    «Problema 3», «3.», «4)»."""
    cuerpo = sorted((ln for ln in lines if HEADER_BOTTOM < ln.box[1] < FIRST_LINES),
                    key=lambda ln: (round(ln.box[1], 2), ln.box[0]))
    palabras = [w for w in items if not w.isdigit()]
    for ln in cuerpo[:2]:
        if (w := word_in(ln.text, palabras)) is not None:
            return w
    for ln in cuerpo[:3]:
        texto = "".join(_CIRCLED.get(c, c) for c in ln.text)
        leido = None
        if texto and texto[0].isdigit() and texto[0] != "0" and (len(texto) == 1 or not texto[1].isdigit()):
            if ln.text[:1] in _CIRCLED or len(texto) == 1 or _START.match(texto) or texto[1] in " a":
                leido = texto[0]
        if leido is None and (m := _PREFIX.match(texto)):
            leido = next(iter(_digits(m.group(2))), None)
        if leido is None and (m := _START.match(texto)):
            leido = next(iter(_digits(m.group(1))), None)
        if leido is not None:
            return leido if leido in items else None
    return None


# --- reading the box from its own crop -------------------------------------------------

INK_MIN_HEIGHT = 0.12
"""A mark counts as handwriting from this share of the crop's height (specks
go by area): at 0.2 small digits (18-21 px) were dropped -- on one test
stack, ink found in 137 boxes instead of 125."""


def ink_crop(crop: np.ndarray) -> np.ndarray | None:
    """The handwriting in a box crop (RGB), cropped tight with a margin on a
    white background: the printed box's lines (long rows and columns of
    ink) and specks left out. Blue pen is light: ink is dark OR coloured.
    None when the box is empty."""
    import cv2

    gris = cv2.cvtColor(crop, cv2.COLOR_RGB2GRAY)
    color = crop.max(axis=2).astype(int) - crop.min(axis=2).astype(int)
    tinta = (gris < 140) | ((color > 60) & (gris < 200))
    tinta[tinta.mean(axis=1) > 0.5, :] = False
    tinta[:, tinta.mean(axis=0) > 0.5] = False
    n, etiquetas, stats, _ = cv2.connectedComponentsWithStats(tinta.astype(np.uint8), connectivity=8)
    trazos = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] >= 25
              and stats[i, cv2.CC_STAT_HEIGHT] >= INK_MIN_HEIGHT * crop.shape[0]
              and stats[i, cv2.CC_STAT_WIDTH] < 0.9 * crop.shape[1]]
    if not trazos:
        return None
    x0 = min(stats[i, cv2.CC_STAT_LEFT] for i in trazos)
    y0 = min(stats[i, cv2.CC_STAT_TOP] for i in trazos)
    x1 = max(stats[i, cv2.CC_STAT_LEFT] + stats[i, cv2.CC_STAT_WIDTH] for i in trazos)
    y1 = max(stats[i, cv2.CC_STAT_TOP] + stats[i, cv2.CC_STAT_HEIGHT] for i in trazos)
    limpio = np.full_like(crop, 255)
    mascara = np.isin(etiquetas, trazos)
    limpio[mascara] = crop[mascara]
    m = int(0.35 * (y1 - y0)) + 2
    trozo = limpio[max(0, y0 - m): y1 + m, max(0, x0 - m): x1 + m]
    return cv2.copyMakeBorder(trozo, m, m, m * 2, m * 2, cv2.BORDER_CONSTANT, value=(255, 255, 255))


# Each digit with the characters a handwritten one is often recognised as
# (the recogniser isn't told it's a number: like a letter's case and accents
# for a name).
_LOOKALIKES = {1: "1lI|i!/]AtT^", 2: "2zZ", 3: "3", 4: "4uhyq+", 5: "5Ss", 6: "6b", 7: "7", 8: "8B", 9: "9g"}
SYMBOLS = [str(d) for d in range(1, 10)] + list("abcdefghijklmnopqrstuvwxyz")


class BoxReader:
    """A box crop's recogniser output turned into the symbols' own space:
    per frame, blank, each digit (with its look-alikes), each letter (any
    case or accent) and anything else, normalised. Kept per page; each list
    item is scored from it in moments (`item_scores`)."""

    def __init__(self, classes: Sequence[str]):
        clases = list(classes)
        self._matriz = np.zeros((len(SYMBOLS), len(clases)), dtype=np.float32)
        for k, c in enumerate(clases):
            for d, letras in _LOOKALIKES.items():
                if c in letras or c == chr(0x2460 + d - 1):
                    self._matriz[d - 1, k] = 1
            base = _plain(c)
            if len(c) == 1 and len(base) == 1 and base.isalpha():
                self._matriz[SYMBOLS.index(base), k] = 1
        self._alguno = (self._matriz.sum(axis=0) > 0).astype(np.float32)

    def symbols(self, probs: np.ndarray) -> np.ndarray:
        """frames x (blank, SYMBOLS..., other), rows summing to 1 (float16: kept per page)."""
        en_simbolo = probs @ self._matriz.T
        blanco = probs[:, 0]
        otro = np.clip(1 - blanco - probs @ self._alguno, 0, None)
        q = np.concatenate([blanco[:, None], en_simbolo, otro[:, None]], axis=1)
        return (q / q.sum(axis=1, keepdims=True)).astype(np.float16)


def _sequence(item: str) -> list[int]:
    texto = item if item.isdigit() else "".join(c for c in _plain(item) if c.isalpha())
    return [SYMBOLS.index(c) + 1 for c in texto if c in SYMBOLS]


def _whole_crop_score(q: np.ndarray, etiquetas: list[int]) -> float:
    """How well the WHOLE crop reads as this sequence (blanks around and
    between, nothing else): its best CTC path against the free best path,
    per symbol, 0..100. Anchored: spotting an item anywhere let one
    vertical stroke make a «1»."""
    if not etiquetas:
        return 0.0
    log_q = np.log(np.clip(q.astype(np.float32), 1e-12, 1))
    estados = [0]
    for e in etiquetas:
        estados += [e, 0]
    n = len(estados)
    menos = -1e9
    v = np.full(n, menos)
    v[0] = log_q[0, 0]
    v[1] = log_q[0, estados[1]]
    for t in range(1, len(log_q)):
        nuevo = np.full(n, menos)
        for k in range(n):
            mejor = v[k]
            if k >= 1:
                mejor = max(mejor, v[k - 1])
            if k >= 2 and estados[k] != 0 and estados[k] != estados[k - 2]:
                mejor = max(mejor, v[k - 2])
            nuevo[k] = mejor + log_q[t, estados[k]]
        v = nuevo
    final = max(v[-1], v[-2])
    libre = float(log_q.max(axis=1).sum())
    return float(100 * np.exp(min(0.0, (final - libre) / len(etiquetas))))


def item_scores(q: np.ndarray, items: Sequence[str]) -> np.ndarray:
    """Each list item's score (0..100) in a box crop: «4» with its
    look-alikes, «ludobonus» letter by letter -- like a name against a line."""
    return np.array([_whole_crop_score(q, _sequence(it)) for it in items])


CROP_READ, CROP_MARGIN = 80.0, 10.0
"""The box crop counts as READ (for «Números distintos», two problems,
nothing read) when its best item scores this much, this far above the next;
as evidence every item's score counts."""


# --- the readings together ---------------------------------------------------------

@dataclass(frozen=True)
class FrontReading:
    """What was read on one answer-sheet front."""

    crop: str | None  # the box crop's item, when it clearly stands out (CROP_READ, CROP_MARGIN)
    crop_scores: tuple[float, ...] | None  # every list item's score in the box crop (None: no ink)
    free_box: str | None
    strict_start: str | None
    explicit_start: bool  # strict_start is a word or «Problema N», not a bare «N)»
    loose_start: str | None

    @property
    def box(self) -> str | None:
        return self.crop or self.free_box

    @property
    def nothing_read(self) -> bool:
        return not (self.crop or self.free_box or self.strict_start or self.loose_start)

    @property
    def disagreeing(self) -> bool:
        """The box and the answer's first line read different problems."""
        return bool(self.box and self.strict_start and self.box != self.strict_start)


WEIGHTS = (4.0, 4.0, 3.5, 1.5)
"""Evidence for a problem (log-odds) from the box crop (4 x each item's
score minus the best one's, /100), the free OCR's box, the strict answer
start and the loose one: fitted on the test stacks, each held out in turn."""

DIGITS = [str(d) for d in range(1, 10)]
"""The list Aurora finds the numbers over when none is given."""

Crop = np.ndarray | None
"""A box crop kept per page: its symbols' probabilities (BoxReader.symbols),
None when the box holds no ink."""


def _crop_read(puntos: np.ndarray | None, items: Sequence[str]) -> str | None:
    """The box crop's item, when it clearly stands out."""
    if puntos is None:
        return None
    orden = np.argsort(-puntos)
    segundo = puntos[orden[1]] if len(puntos) > 1 else 0.0
    if puntos[orden[0]] >= CROP_READ and puntos[orden[0]] - segundo >= CROP_MARGIN:
        return items[int(orden[0])]
    return None


def read_front(lines: Sequence["OcrLine"], crop: Crop, items: Sequence[str],
               names: Mapping[str, Sequence[str]] | None = None) -> FrontReading:
    """One front's readings for a list: its OCR lines and its box crop's
    symbols (read once), both scored again in moments whenever the list
    changes. `names`: a problem's other names («bonus»: «extra»), each read
    as it, its best score its own."""
    todos = [n for item in items for n in (names or {}).get(item, (item,))]
    de = {n: item for item in items for n in (names or {}).get(item, (item,))}
    crudos = item_scores(crop, todos) if crop is not None and len(todos) else None
    puntos = None
    if crudos is not None:
        puntos = np.array([max(float(s) for n, s in zip(todos, crudos, strict=True) if de[n] == item)
                           for item in items])
    estricto = strict_start(lines, todos)
    libre, suelto = free_box(lines, todos), loose_start(lines, todos)
    return FrontReading(
        crop=_crop_read(puntos, items),
        crop_scores=tuple(float(x) for x in puntos) if puntos is not None else None,
        free_box=de.get(libre) if libre else None,
        strict_start=de.get(estricto[0]) if estricto else None,
        explicit_start=bool(estricto and estricto[1]),
        loose_start=de.get(suelto) if suelto else None,
    )


def evidence(reading: FrontReading, items: Sequence[str]) -> np.ndarray:
    """Log-evidence for each list item, up to a constant; nothing read: zeros."""
    v = np.zeros(len(items))
    if reading.crop_scores is not None:
        puntos = np.array(reading.crop_scores)
        v += WEIGHTS[0] * (puntos - puntos.max()) / 100
    for valor, peso in ((reading.free_box, WEIGHTS[1]),
                        (reading.strict_start, WEIGHTS[2]), (reading.loose_start, WEIGHTS[3])):
        if valor is not None and valor in items:
            v[list(items).index(valor)] += peso
    return v


def two_problems(reading: FrontReading) -> tuple[str, str] | None:
    """(the answer's, the box's) when the box and an explicit marker in the
    answer read different problems: the first answered at the top of the
    other's sheet. On the test stacks: 3 proposals, 2 right."""
    if reading.box and reading.strict_start and reading.explicit_start and reading.box != reading.strict_start:
        return reading.strict_start, reading.box
    return None


# --- the block model -----------------------------------------------------------------

CONTINUE, NEXT_NEW, OTHER_NEW, BACK = 0.35, 0.57, 0.06, 0.02
"""From one front to the next: the same problem; the next one not seen yet
in the list; any other not seen yet (shared among them); one seen before.
"Continue" lower (0.25) made one held-out stack's continuation sheets
confidently wrong."""

SURE = 0.9
"""A front's problem is shown as read from this probability; under it, amber."""

GUESS_MIN = 0.6
"""Under this, no guess: the sheet is left «Sin problema» (on the test
stacks amber guesses under 0.6 were right 36% of the time, from 0.6 72%;
with nothing read at all, 1 in 8)."""

_PRUNE = 12.0  # states this many nats under the best at a front are dropped (e^-12: nothing to a posterior)


def doubt(reading: FrontReading, probabilities: np.ndarray) -> str | None:
    """Why a front's problem needs a look, or None when it's sure: nothing
    read (no ink in the box, nothing in the text) or under GUESS_MIN, no
    guess at all («sin problema»), unless a box and answer read different
    problems clearly («distintos»: the guess is one of them); else under
    SURE («poco seguro»)."""
    if reading.disagreeing and two_problems(reading) is None:
        return "distintos"  # both readings clear: the guess is one of them
    if (reading.nothing_read and reading.crop_scores is None) or float(probabilities.max()) < GUESS_MIN:
        return "sin problema"
    if reading.nothing_read:
        return "poco seguro"  # ink in the box, nothing clear: a guess from it and the neighbours
    return None if float(probabilities.max()) >= SURE else "poco seguro"


def posteriors(evidences: Sequence[np.ndarray]) -> list[np.ndarray]:
    """Each front's probability per list item, for one exam's fronts in
    order (forward-backward over (problem, problems seen))."""
    if not evidences:
        return []
    n = len(evidences[0])
    seguir, siguiente, otro, volver = (math.log(x) for x in (CONTINUE, NEXT_NEW, OTHER_NEW, BACK))

    def salidas(a: int, vistos: int):
        nuevos = [b for b in range(n) if not vistos >> b & 1]
        proximo = min((b for b in nuevos if b > a), default=None)
        yield (a, vistos), seguir
        for b in nuevos:
            yield (b, vistos | 1 << b), siguiente if b == proximo else otro - math.log(max(1, len(nuevos) - 1))
        for b in range(n):
            if b != a and vistos >> b & 1:
                yield (b, vistos), volver

    adelante: list[dict] = [{(b, 1 << b): (siguiente if b == 0 else otro) + evidences[0][b] for b in range(n)}]
    for t in range(1, len(evidences)):
        capa: dict = {}
        for estado, lp in adelante[-1].items():
            for (b, vistos), w in salidas(*estado):
                valor = lp + w + evidences[t][b]
                capa[(b, vistos)] = np.logaddexp(capa[(b, vistos)], valor) if (b, vistos) in capa else valor
        mejor = max(capa.values())
        adelante.append({e: v for e, v in capa.items() if v > mejor - _PRUNE})
    atras: list[dict] = [dict.fromkeys(adelante[-1], 0.0)]
    for t in range(len(evidences) - 2, -1, -1):
        siguiente_capa = atras[0]
        capa = {}
        for estado in adelante[t]:
            total = -np.inf
            for destino, w in salidas(*estado):
                if destino in siguiente_capa:
                    total = np.logaddexp(total, w + evidences[t + 1][destino[0]] + siguiente_capa[destino])
            capa[estado] = total
        atras.insert(0, capa)
    resultado = []
    for t in range(len(evidences)):
        lp = {e: adelante[t][e] + atras[t].get(e, -np.inf) for e in adelante[t]}
        total = np.logaddexp.reduce(list(lp.values()))
        p = np.zeros(n)
        for (a, _), v in lp.items():
            p[a] += math.exp(v - total)
        resultado.append(p)
    return resultado


def numbers_read(readings: Sequence[Sequence[FrontReading]]) -> list[str]:
    """Without a list: "1".."N", N the largest number read in the box in
    at least two exams (a one-off misread doesn't add problems)."""
    en_examenes: dict[int, int] = {}
    for examen in readings:
        for d in {r.box for r in examen if r.box and r.box.isdigit()}:
            en_examenes[int(d)] = en_examenes.get(int(d), 0) + 1
    n = max((d for d, k in en_examenes.items() if k >= 2), default=1)
    return [str(i) for i in range(1, n + 1)]


# --- the statement's pages without the originals -------------------------------------

STATEMENT_SIMILARITY = 0.85
"""A front this like its position's median look is the statement's."""
STATEMENT_SHARE = 0.8
"""...in at least this share of the exams, for the position to count. On
the test stacks: exactly the pages the originals' print gives, wherever
the statement is at the exam's start."""
STATEMENT_MIN_EXAMS = 3
"""With fewer exams there's nothing to compare: the statement is the
cover's sheet."""


def statement_fronts(looks: Sequence[Sequence[tuple[np.ndarray, np.ndarray]]]) -> list[int]:
    """How many fronts at each exam's start are the statement's: `looks`
    per exam, its fronts' (upright, turned) whole-page looks in order
    (cover_look.fingerprint). Position by position from the cover, while
    nearly every exam's front there looks alike; an exam out of line stops
    there. Backs follow their front. The cover is always the statement's."""
    if len(looks) < STATEMENT_MIN_EXAMS:
        return [min(1, len(fronts)) for fronts in looks]
    cuantas = [0] * len(looks)
    vivos = list(range(len(looks)))
    pos = 0
    while vivos:
        frentes = [k for k in vivos if pos < len(looks[k])]
        if len(frentes) < STATEMENT_SHARE * len(looks):
            break
        ref = looks[frentes[0]][pos][0]
        derechas = [max(looks[k][pos], key=lambda a: float(a @ ref)) for k in frentes]
        m = np.median(np.stack(derechas), axis=0)
        m = m - m.mean()
        norma = float(np.linalg.norm(m))
        if norma <= 1e-6:
            break
        m = m / norma
        parecidas = [k for k in frentes if max(float(a @ m) for a in looks[k][pos]) >= STATEMENT_SIMILARITY]
        if len(parecidas) < STATEMENT_SHARE * len(looks):
            break
        for k in parecidas:
            cuantas[k] += 1
        vivos = parecidas
        pos += 1
    return [max(n, min(1, len(fronts))) for n, fronts in zip(cuantas, looks, strict=True)]


# --- the reader: the box crops rendered ------------------------------------------------

class ProblemReader:
    """Reads the box crops of the answer-sheet fronts with the recogniser of
    `scorer` (the name reader's: the same band detection read), where the
    OCR lines detection kept place them."""

    def __init__(self, scorer: "CtcLineScorer", lines_by_page: Mapping[int, Sequence["OcrLine"]]):
        self._scorer = scorer
        self._lines = lines_by_page
        self._box = BoxReader(scorer.classes)
        self._label = template_label(lines_by_page)

    def read_crops(self, fronts: Sequence[int],
                   on_progress: Callable[[int, int], None] | None = None) -> dict[int, Crop]:
        resultado = {}
        for i, p in enumerate(fronts, start=1):
            resultado[p] = self._crop(p, self._lines.get(p, []))
            if on_progress is not None:
                on_progress(i, len(fronts))
        return resultado

    def read(self, fronts: Sequence[int], items: Sequence[str]) -> dict[int, FrontReading]:
        """Every front's readings for a list (the crops read now)."""
        cajas = self.read_crops(fronts)
        return {p: read_front(self._lines.get(p, []), cajas[p], items) for p in fronts}

    def _crop(self, page: int, lines: Sequence["OcrLine"]) -> Crop:
        """The box's symbols from its own crop (None: no ink)."""
        if self._label is None:
            return None
        propia = _own_label(lines)
        _, y0, _, y1 = propia.box if propia is not None else self._label
        alto = y1 - y0
        fila = (self._label[2] + 0.003, y0 - 0.5 * alto, 0.985, y1 + 0.5 * alto)

        def leer() -> Crop:
            recorte = self._scorer.crop(self._scorer.band(page), fila)
            tinta = ink_crop(recorte) if recorte is not None else None
            if tinta is None:
                return None
            return self._box.symbols(self._scorer.probabilities([tinta])[0])

        return self._scorer.recall(("problem box", fila), page, leer)
