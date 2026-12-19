"""Splitting by problem: which problem each answer sheet holds, read from
the «Problema:» box and the answer's first lines, and decided per exam by a
model of how problems follow each other. Asked for on the upload screen;
nothing here runs otherwise.

The pieces, all pure (OCR lines and the recogniser's probabilities in,
readings out), but ProblemReader, which renders the box crops:

- **The problem list** (`parse_problem_list`): printer-style ranges and
  words in the expected order -- «1-5, bonus», «cuestión, 1-3».
- **Readings per answer-sheet front** (odd pages after the statement):
  the box from its own tight crop (the handwriting found by colour or
  darkness, the printed lines removed, decoded over the digits and the
  letters a handwritten digit is read as); the box as the free OCR read it
  (a digit written against the label, a list word); the answer's first
  line as a strict marker («Problema 3», «Ejercicio 2», «3)», «③», a list
  word; never «Tema N», a part's title); the first lines read loosely.
- **The block model** (`posteriors`): per exam, a front continues the
  previous problem or starts one not seen yet in that exam (the next in
  the list likeliest), a problem coming back is rare -- so problems handed
  in out of order raise nothing when they're read. Forward-backward over
  (problem, problems seen) gives each front's probability per problem;
  under SURE it's shown amber.
- **Two problems on one sheet** (`two_problems`): the box and an explicit
  marker in the answer read different problems (the short «Cuestión»
  answered at the top of problem 1's sheet).
- **The statement's pages without the originals** (`statement_fronts`):
  the fronts at each exam's start that look alike in nearly every exam.

Measured on three test stacks (397 fronts labelled by eye): 283 fronts
sure and none wrong; 23-35% to look at (`doubt`), depending mostly on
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


def parse_problem_list(text: str) -> list[str]:
    """«1-5, bonus» -> ["1", "2", "3", "4", "5", "bonus"]: ranges of numbers
    and words, comma-separated, in order. Words keep how they were typed
    («Cuestión»); two items alike once case and accents are ignored are
    the same one."""
    items: list[str] = []
    for part in (p.strip() for p in text.split(",")):
        if not part:
            continue
        if m := re.fullmatch(r"(\d{1,2})\s*-\s*(\d{1,2})", part):
            a, b = int(m.group(1)), int(m.group(2))
            if a < 1 or b < a:
                raise ProblemListError(f"«{part}» no es un intervalo válido: escríbelo de menor a mayor, como «1-5».")
            items += [str(n) for n in range(a, b + 1)]
        elif re.fullmatch(r"\d{1,2}", part):
            if int(part) < 1:
                raise ProblemListError("Los problemas se numeran desde el 1.")
            items.append(str(int(part)))
        elif re.fullmatch(r"[^\W\d_][\w ]*", part):
            items.append(part)
        else:
            raise ProblemListError(f"«{part}» no es un problema: usa números, intervalos («1-5») o palabras.")
    vistos: set[str] = set()
    for item in items:
        if _plain(item) in vistos:
            raise ProblemListError(f"«{item}» está repetido.")
        vistos.add(_plain(item))
    if len(items) > MAX_PROBLEMS:
        raise ProblemListError(f"Son {len(items)} problemas: como mucho, {MAX_PROBLEMS}.")
    return items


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
              and stats[i, cv2.CC_STAT_HEIGHT] >= 0.2 * crop.shape[0]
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


# Each digit with the characters a handwritten one is often recognised as.
_LOOKALIKES_CROP = {1: "1lI|i!/]AtT^", 2: "2zZ", 3: "3", 4: "4uhyq+", 5: "5Ss", 6: "6b", 7: "7", 8: "8B", 9: "9g"}

CROP_CONFIDENCE = 0.5
"""A digit read from the box crop counts from this confidence (its share
of the frames that hold something): 94% right from here, 98% from 0.9."""


class DigitDecoder:
    """Decodes a box crop's frames over blank + the digits 1-9 only, each
    with its look-alike characters."""

    def __init__(self, classes: Sequence[str]):
        self._grupos = np.zeros((len(classes), 10), dtype=np.float32)
        self._grupos[0, 0] = 1
        for d, letras in _LOOKALIKES_CROP.items():
            for c in letras + chr(0x2460 + d - 1):
                if c in classes:
                    self._grupos[list(classes).index(c), d] = 1

    def decode(self, probs: np.ndarray) -> tuple[list[str], float]:
        """(digits read, confidence): the confidence is the best frame's
        digit share among the frames that hold something -- the recogniser
        is often unsure a lone digit is there at all, yet sure which one."""
        sub = probs @ self._grupos[: probs.shape[1]]
        otro = 1 - sub.sum(axis=1, keepdims=True)
        sub = np.concatenate([sub[:, :1] + otro, sub[:, 1:]], axis=1)
        leidos, previo = [], 0
        for k in sub.argmax(axis=1):
            if k and k != previo:
                leidos.append(str(int(k)))
            previo = k
        if not leidos:
            return [], 0.0
        escrito = 1 - probs[:, 0:1]
        return leidos, float((sub[:, 1:] / np.maximum(escrito, 1e-6)).max())


# --- the readings together ---------------------------------------------------------

@dataclass(frozen=True)
class FrontReading:
    """What was read on one answer-sheet front."""

    crop: str | None  # the box crop's first digit, from CROP_CONFIDENCE
    crop_confidence: float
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
"""Evidence for a problem (log-odds) from the box crop (times its
confidence), the free OCR's box, the strict answer start and the loose
one: fitted on the test stacks, each held out in turn."""


DIGITS = [str(d) for d in range(1, 10)]
"""What a box crop is read over: every digit, whatever the list (changing
the list never means reading again)."""

Crop = tuple[str | None, float]
"""A box crop's raw reading: its first digit (None: nothing) and confidence."""


def read_front(lines: Sequence["OcrLine"], crop: Crop, items: Sequence[str]) -> FrontReading:
    """One front's readings for a list: its OCR lines (cheap, read again
    whenever the list changes) and its box crop (read once)."""
    digito, confianza = crop
    estricto = strict_start(lines, items)
    return FrontReading(
        crop=digito if digito in items and confianza >= CROP_CONFIDENCE else None,
        crop_confidence=confianza,
        free_box=free_box(lines, items),
        strict_start=estricto[0] if estricto else None,
        explicit_start=bool(estricto and estricto[1]),
        loose_start=loose_start(lines, items),
    )


def evidence(reading: FrontReading, items: Sequence[str]) -> np.ndarray:
    """Log-evidence for each list item, up to a constant; nothing read: zeros."""
    v = np.zeros(len(items))
    for valor, peso in ((reading.crop, WEIGHTS[0] * reading.crop_confidence), (reading.free_box, WEIGHTS[1]),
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

_PRUNE = 12.0  # states this many nats under the best at a front are dropped (e^-12: nothing to a posterior)


def doubt(reading: FrontReading, probabilities: np.ndarray) -> str | None:
    """Why a front's problem needs a look, or None when it's sure: nothing
    read is always a guess («sin leer», however likely), a box and answer
    reading different problems always a look («distintos»), else under
    SURE («poco seguro»)."""
    if reading.nothing_read:
        return "sin leer"
    if reading.disagreeing and two_problems(reading) is None:
        return "distintos"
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
        self._decoder = DigitDecoder(scorer.classes)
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
        """The box's first digit from its own crop, and its confidence."""
        if self._label is None:
            return None, 0.0
        propia = _own_label(lines)
        _, y0, _, y1 = propia.box if propia is not None else self._label
        alto = y1 - y0
        fila = (self._label[2] + 0.003, y0 - 0.5 * alto, 0.985, y1 + 0.5 * alto)
        recorte = self._scorer.crop(self._scorer.band(page), fila)
        tinta = ink_crop(recorte) if recorte is not None else None
        if tinta is None:
            return None, 0.0
        digitos, confianza = self._decoder.decode(self._scorer.probabilities([tinta])[0])
        return (digitos[0] if digitos else None), confianza
