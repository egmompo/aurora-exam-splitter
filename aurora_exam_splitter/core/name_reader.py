"""Reading handwritten names: proposes which Moodle student wrote each exam.

Works on the lines split detection already read (boundary_detector.OcrLine,
every candidate page's header band): no second OCR detection pass. In
short:

1. The printed template is learned from the pages themselves, separately
   for covers (the split pages) and answer sheets: words and whole lines
   that repeat in a large share of the exams. What's left are the
   handwriting lines.
2. Each part of each candidate's name is scored against every handwriting
   line of the exam's front pages (cover and answer sheets) -- directly,
   with the recogniser's own character probabilities (ctc_scorer.py,
   given as `scorer`); each page keeps each part's best line.
3. Those scores become probabilities (likelihood tables, summed over pages
   and parts, Sinkhorn over exams x students); the Hungarian algorithm
   picks the likeliest assignment, each student once; a pick under
   DOUBTFUL_PROBABILITY is doubtful.

(An earlier version fuzzy-matched the parts against OCR's text and judged
doubt by a pick's "regret"; direct scoring read more names right, with far
fewer doubtful picks.)

The probability maths here is pure; the scorer reads line crops from the
PDF (the unit tests pass a stand-in).
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

import numpy as np
from rapidfuzz import fuzz, process

from .boundary_detector import OcrLine
from .split_plan import Proposal

TEMPLATE_SHARE = 0.25
"""In >= this share of the exams (and at least 2), on pages of one kind
(covers / answer sheets): printed. Counted by exam, not by page: a
student's name repeats on their own answer sheets, the template repeats
across exams."""

TEMPLATE_LINE_SIMILARITY = 80

# The assign screen frames, on each page, the line where each part of the
# assigned student's name matched best -- when it matched at least this
# well (0..100; marks_on_page). Measured on three test stacks: real
# matches 45 and up (a surname misread by one letter: 58), junk 25 and
# below.
NAME_BOX_SCORE = 50

# Split edits keep the learned template until this share of the splits
# differ from those it was learned on (_extract).
TEMPLATE_RELEARN_SHARE = 0.1
"""A line this similar (rapidfuzz ratio) to a frequent line is that printed line."""

MIN_PART_LETTERS = 3
"""Name parts shorter than this ("de", "y") don't count."""

ZONE_MARGIN = (0.03, 0.015, 0.08, 0.015)
"""Learned name zone margins (left, top, right, bottom), page fractions:
more on the right, where long names run on."""

ZONE_MATCH = 65
"""A name part matching a cover line at least this well (partial ratio)
says where the name was written. Looser than a reliable reading: it only
locates the field (cover handwriting reads poorly; the 10%/90% quantiles
in _learn_zone trim the odd stray line)."""

SUGGESTIONS = 3

# ---------------------------------------------------------------------------
# Probabilities (with direct CTC scoring; ctc_scorer.py). Each page's best
# score for each name part becomes a log-likelihood ratio -- right student
# vs. anyone -- from these tables (score bins of 5 points, 0..100), summed
# over the exam's pages and the candidate's parts; Sinkhorn turns the exams
# x candidates matrix into probabilities (each exam one student, each
# student at most one exam, the rest "absent"). The tables were learned
# WITHOUT labels (EM) on four test stacks' PP-OCRv5 readings, and the
# scale on all four; every exam given >= 0.9 was right (108 of 112). They
# depend on the recogniser, not on
# the exam template: re-learn them if the OCR model changes.
# ---------------------------------------------------------------------------

LLR_COVER = np.array([-1.126, -1.225, -0.32, 0.519, 1.032, 0.984, 2.106, 2.311, 2.399, 2.503,
                      2.822, 2.752, 2.582, 3.178, 3.041, 2.953, 2.741, 3.326, 3.165, 3.169])
LLR_SHEET = np.array([-1.267, -0.824, -0.334, -0.102, 0.333, 0.701, 0.745, 1.625, 1.773, 2.213,
                      2.115, 2.458, 2.582, 2.596, 2.807, 2.93, 2.931, 2.953, 3.003, 3.033])
PROBABILITY_SCALE = 2.5
"""Sharpens the summed log-likelihoods (pages and parts aren't independent
evidence). Best on all four sets: ~2.7; per set 1.6-6; slightly
conservative."""

DOUBTFUL_PROBABILITY = 0.9
"""With probabilities, a pick below this is doubtful ("confirm this one")."""

SHEET_SHOWS_NAME = 0.5
"""An answer sheet either shows the student's name readably or not (not
written there, or too small or faint to read): its evidence for a
candidate is log(pi * LR + 1 - pi), LR the product of the name parts'
ratios. An unreadable sheet then weighs the same for every candidate:
summing each missing part's ratio instead punished a name once per part
on every such sheet -- a long exam with tiny writing went to the
shortest names (a 4-part name read on the cover lost to a 2-part one
read nowhere). Measured on the test stacks: any value 0.3-0.7 gives the
same picks; 0.9 adds amber."""

# ---------------------------------------------------------------------------
# Class groups (only with Moodle's course table). The
# letter a student writes in the "Grupo" field (cover and answer sheets) is
# taken from the OCR's own reading of the field (written_group): a lone
# letter of the course's groups, after the year ("2ºC", "1E", "2C GFIS").
# Each page's reading is right but for GROUP_PAGE_ERROR; the pages together
# give the exam's distribution q over the letters. That becomes bounded
# evidence for each candidate, added to the names' log-likelihoods:
# log P(q | the candidate's group) / P(q), with the student writing the
# wrong letter at GROUP_WRITING_ERROR. Never a filter (students may get
# their group wrong, not their name), zero where there's nothing to compare.
# Scoring each letter in a crop after the label (as the names are) read the
# group wrong on 32 of 246 exams of a 254-exam test stack, most of them
# sure: the cut, placed in proportion to the label's characters, clipped
# the handwritten letter (a G scored as C, an F as E), and a G read "6"
# counted for nothing. The free reading: 7 wrong, none of them sure.
# ---------------------------------------------------------------------------

GROUP_PAGE_ERROR = 0.25
"""How often a page's reading of the field gives another of the course's
letters: 4 % of pages on that test stack, but not independently -- one
hand's G read as C on two of its three pages -- so an exam's pages count
for less than independent readings would."""

GROUP_CONTRADICTION = 0.9
"""A group written this clearly (the exam's distribution, _written_group)
that isn't the pick's group makes the pick doubtful, however likely: a
second check besides the names. On the 254-exam stack it turns one right
pick amber (scoring letters, it turned 23); and the exam that stack's
names once gave, sure, to a student who hadn't handed in reads F at
0.999 on its pages, while every such student was in another group."""

GROUP_LOOKALIKES = {"6": "G", "8": "B"}
"""A lone digit the recogniser reads for a handwritten letter."""

GROUP_WRITING_ERROR = 0.05
"""How often a student writes another group's letter."""

GROUP_DISPLAY_CHARS = 6
"""A piece beside the "Grupo" label counts as the written group when it's
this short (group_display_box)."""


def group_letter(group: str) -> str | None:
    """The letter students write for a Moodle group: its one standalone
    capital ("GRADO-1-C - Anual", "GRADO-2-C - Sem. 1": C), or None."""
    letras = re.findall(r"(?<![A-Za-z])([A-Z])(?![A-Za-z])", group)
    return letras[0] if letras else None


def group_display_box(lines: list[OcrLine]) -> tuple | None:
    """The "Grupo" field to frame on the assign screen: its printed label
    and what's written right after it -- only short pieces (a letter, "2ºF"),
    never a longer line beside it (group_field_boxes takes those too, for
    reading: in 01 the name's line sits just right of "GRUPO:"). Without a
    letter read, the label and a little room after it: where to look."""
    for linea in lines:
        texto = unicodedata.normalize("NFKD", linea.text).encode("ascii", "ignore").decode().lower()
        if re.search(r"grup[o0]?\W*", texto) is None:
            continue
        x0, y0, x1, y1 = linea.box
        centro = (y0 + y1) / 2
        cortas = [o.box for o in lines if o is not linea and x1 - 0.01 <= o.box[0] < x1 + 0.08
                  and o.box[1] <= centro <= o.box[3] and len(o.text.replace(" ", "")) <= GROUP_DISPLAY_CHARS]
        derecha = max([x1 + 0.04] + [b[2] for b in cortas])
        return (x0, min([y0] + [b[1] for b in cortas]), min(derecha, 1.0), max([y1] + [b[3] for b in cortas]))
    return None


def group_field_text(lines: list[OcrLine]) -> str | None:
    """What the OCR read in the "Grupo" field on a page: the label's line
    after the label, and any line just to its right on the same row (the
    letter is often read apart). None when the page has no such label."""
    for linea in lines:
        m = re.search(r"grup[o0]?\W*", linea.text, re.IGNORECASE)
        if m is None:
            continue
        x0, y0, x1, y1 = linea.box
        centro = (y0 + y1) / 2
        derecha = sorted((o for o in lines if o is not linea and x1 - 0.01 <= o.box[0] < x1 + 0.15
                          and o.box[1] <= centro <= o.box[3]), key=lambda o: o.box[0])
        return " ".join([linea.text[m.end():], *(o.text for o in derecha)]).strip()
    return None


def written_group(text: str | None, letters: list[str]) -> str | None:
    """The group letter in a field's reading: its first piece that is one of
    `letters` on its own, after a year digit ("2C", "2ºC", "20A", "1oE";
    "ZE": a 2 read as Z; the degree sign splits pieces too) -- any case, any
    accent; a lone "6" or "8" as the letter it was written for
    (GROUP_LOOKALIKES). Longer words (the degree's name) and anything else:
    None."""
    if not text:
        return None
    sin_acentos = unicodedata.normalize("NFKD", text.replace("€", "E")).encode("ascii", "ignore").decode()
    for pieza in re.split(r"[^0-9A-Za-z]+", sin_acentos):
        if len(pieza) > 1:
            pieza = re.sub(r"^[1-6Z][o0]?(?=[A-Za-z0-9]$)", "", pieza)
        pieza = GROUP_LOOKALIKES.get(pieza, pieza).upper()
        if len(pieza) == 1 and pieza in letters:
            return pieza
    return None


def group_term(q_by_exam: list[np.ndarray | None], candidate_letters: list[int | None], n_letters: int) -> np.ndarray:
    """exams x candidates log-likelihood ratios from each exam's letter
    distribution (None: nothing read) and each candidate's group letter
    (an index, or None: no group) -- 0 wherever there's nothing to compare."""
    error = GROUP_WRITING_ERROR / max(n_letters - 1, 1)
    escrita = np.full((n_letters, n_letters), error)  # P(writes w | group g), [w, g]
    np.fill_diagonal(escrita, 1 - GROUP_WRITING_ERROR)
    resultado = np.zeros((len(q_by_exam), len(candidate_letters)))
    for e, q in enumerate(q_by_exam):
        if q is None:
            continue
        por_grupo = q @ escrita  # P(this reading | group g)
        marginal = float(por_grupo.mean())  # groups equally likely
        for j, g in enumerate(candidate_letters):
            if g is not None:
                resultado[e, j] = np.log(por_grupo[g] / marginal)
    return resultado


def sinkhorn(loglik: np.ndarray, iterations: int = 200) -> np.ndarray:
    """P(exam e is candidate c): each exam exactly one candidate, each
    candidate at most one exam -- the exams x candidates matrix plus an
    "absent" row holding the remaining mass (neutral evidence), normalised
    alternately by rows and columns.
    The same iterations as in the log domain, done on the kernel itself
    (exp, once): each is then two matrix-vector products. In the log domain
    they took 1 s at 349 exams x 354 students (07), on every split edit;
    now a few ms. Each row is shifted by its maximum first (absorbed by its
    row scaling), so the kernel is in (0, 1] and nothing overflows; an
    entry that underflows to 0 was ~e^-700 against its row's best."""
    n, m = loglik.shape
    log_k = np.vstack([PROBABILITY_SCALE * loglik, np.zeros((1, m))])
    log_k = log_k - log_k.max(axis=1, keepdims=True)
    k = np.exp(log_k)
    mass = np.append(np.ones(n), max(m - n, 1e-9))
    u, v = np.ones(n + 1), np.ones(m)
    tiny = np.finfo(float).tiny
    for _ in range(iterations):
        u = mass / np.maximum(k @ v, tiny)
        v = 1.0 / np.maximum(k.T @ u, tiny)
    return (k * u[:, None] * v[None, :])[:n]


def _llr(scores: np.ndarray, table: np.ndarray) -> np.ndarray:
    return table[np.clip((np.asarray(scores) // 5).astype(int), 0, len(table) - 1)]


def normalize(text: str) -> str:
    sin_acentos = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]+", " ", sin_acentos.lower()).strip()


def name_parts(name: str) -> list[str]:
    partes = normalize(name).split()
    largas = [p for p in partes if len(p) >= MIN_PART_LETTERS]
    return largas or partes  # a name made only of short parts still counts


def _minimum(groups: list[list[OcrLine]]) -> float:
    return max(2.0, TEMPLATE_SHARE * len(groups))


def template_words(groups: list[list[OcrLine]]) -> set[str]:
    """Words printed on the template: in a large share of these groups (one
    group per exam: its cover, or all its answer sheets' lines)."""
    por_grupo: Counter[str] = Counter()
    for lineas in groups:
        por_grupo.update({w for linea in lineas for w in normalize(linea.text).split()})
    minimo = _minimum(groups)
    return {w for w, n in por_grupo.items() if n >= minimo}


def template_lines(groups: list[list[OcrLine]]) -> list[str]:
    """Whole printed lines (spaceless), found fuzzily in a large share of
    these groups: OCR glues printed words differently each time, so word
    frequency alone misses them."""
    lineas, grupo_de = [], []
    for k, ls in enumerate(groups):
        for linea in ls:
            t = normalize(linea.text).replace(" ", "")
            if len(t) >= 3:
                lineas.append(t)
                grupo_de.append(k)
    if not lineas:
        return []
    similares = process.cdist(lineas, lineas, scorer=fuzz.ratio, score_cutoff=TEMPLATE_LINE_SIMILARITY) > 0
    grupos = np.array(grupo_de)
    minimo = _minimum(groups)
    return sorted({lineas[i] for i in range(len(lineas)) if len(set(grupos[similares[i]])) >= minimo})


@dataclass(frozen=True)
class _Template:
    words: set[str]
    lines: list[str]

    @property
    def long_words(self) -> list[str]:
        return sorted((w for w in self.words if len(w) >= 4), key=len, reverse=True)

    @property
    def short_words(self) -> list[str]:
        return sorted((w for w in self.words if len(w) < 4), key=len, reverse=True)


def _strip_glued(word: str, template: _Template) -> str:
    """Printed words glued to the start or end of a handwritten one
    ("nombreyapellidoslouis" -> "louis"), repeatedly. Short printed
    words ("y", "de") only go when another printed word follows them
    (or precedes them, at the end), so a surname like "delambre" keeps its "del"."""
    largas, cortas = template.long_words, template.short_words
    for _ in range(2):  # prefixes, then suffixes (on the reversed word)
        cambiado = True
        while cambiado and word:
            cambiado = False
            for t in largas:
                if word.startswith(t):
                    word, cambiado = word[len(t):], True
                    break
            else:
                for t in cortas:
                    resto = word[len(t):]
                    if word.startswith(t) and any(resto.startswith(x) for x in largas):
                        word, cambiado = resto, True
                        break
        word = word[::-1]
        largas = [t[::-1] for t in largas]
        cortas = [t[::-1] for t in cortas]
    return word


def handwriting(lines: list[OcrLine], template: _Template) -> list[tuple[str, tuple]]:
    """A page's handwriting candidates: (letters without spaces, box)."""
    resultado = []
    for linea in lines:
        letras = sum(c.isalpha() for c in linea.text)
        if letras < 3 or letras / max(len(linea.text.replace(" ", "")), 1) < 0.6:
            continue  # formulas, numbers
        entera = normalize(linea.text).replace(" ", "")
        if template.lines and process.extractOne(
            entera, template.lines, scorer=fuzz.ratio, score_cutoff=TEMPLATE_LINE_SIMILARITY
        ):
            continue  # a printed line
        restos = [_strip_glued(w, template) for w in normalize(linea.text).split() if w not in template.words]
        limpia = "".join(restos)
        if len(limpia) >= 3:
            resultado.append((limpia, linea.box))
    return resultado


def hungarian_max(scores: np.ndarray) -> list[int | None]:
    """Maximum-total assignment of rows to distinct columns (each row gets
    a column; with more rows than columns, some rows get None). The
    classic O(n^2 m) shortest-augmenting-path algorithm, vectorized over
    columns -- a few ms for a class-sized matrix, no scipy needed."""
    n, m = scores.shape
    if n == 0 or m == 0:
        return [None] * n
    if n > m:
        por_columna = hungarian_max(scores.T)
        filas: list[int | None] = [None] * n
        for col, fila in enumerate(por_columna):
            if fila is not None:
                filas[fila] = col
        return filas
    coste = -scores.astype(float)
    u = np.zeros(n + 1)
    v = np.zeros(m + 1)
    p = np.zeros(m + 1, dtype=int)  # p[j]: row (1-based) assigned to column j; 0 = none
    camino = np.zeros(m + 1, dtype=int)
    for i in range(1, n + 1):
        p[0] = i
        j0 = 0
        minv = np.full(m + 1, np.inf)
        usada = np.zeros(m + 1, dtype=bool)
        while True:
            usada[j0] = True
            i0 = p[j0]
            libres = ~usada[1:]
            actual = coste[i0 - 1] - u[i0] - v[1:]
            mejora = libres & (actual < minv[1:])
            minv[1:][mejora] = actual[mejora]
            camino[1:][mejora] = j0
            candidatos = np.where(libres, minv[1:], np.inf)
            j1 = int(np.argmin(candidatos)) + 1
            delta = candidatos[j1 - 1]
            u[p[usada]] += delta
            v[usada] -= delta
            minv[~usada] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while j0:
            j1 = camino[j0]
            p[j0] = p[j1]
            j0 = j1
    resultado: list[int | None] = [None] * n
    for j in range(1, m + 1):
        if p[j]:
            resultado[p[j] - 1] = j - 1
    return resultado


class NameReader:
    """Proposes an exam -> student assignment from the OCR'd lines.

    `page_lines`: every candidate (front) page's lines, from detection.
    `candidates`: (id_alumno, "Nombre Apellidos") of every Moodle student.
    `scorer`: a ctc_scorer.CtcLineScorer -- name parts scored directly with
    the recogniser's character probabilities (anything with its
    `score(page, boxes, parts) -> lines x parts, 0..100`: the unit tests
    pass a stand-in).
    Used by SplitPlan as its proposer (its `propose` and `best_free`); the
    last proposal also gives the "Asignar a…" list's suggestions (with their
    probabilities) and the name zone to pre-draw."""

    def __init__(self, page_lines: dict[int, list[OcrLine]], candidates: list[tuple[str, str]], scorer,
                 groups: dict[str, str] | None = None):
        """`groups`: each candidate's class group (Moodle's course table,
        core/groups.py), or None: then the written group isn't read."""
        self._lines = page_lines
        self._scorer = scorer
        self._line_scores: dict[tuple[int, tuple], np.ndarray] = {}  # (page, line box) -> score per part
        self._ids = [c[0] for c in candidates]
        self._index = {i: k for k, i in enumerate(self._ids)}
        self._fronts: dict[int, list[int]] = {}  # exam start page -> its pages with handwriting
        partes = [name_parts(nombre) for _, nombre in candidates]
        self._parts = sorted({p for ps in partes for p in ps})
        indice = {p: k for k, p in enumerate(self._parts)}
        # candidate x part weights: each name's parts, weighted by length, summing to 1
        self._weights = np.zeros((len(candidates), len(self._parts)))
        for c, ps in enumerate(partes):
            total = sum(len(p) for p in ps) or 1
            for p in ps:
                self._weights[c, indice[p]] += len(p) / total
        self._candidate_parts = partes
        self._scores: dict[int, np.ndarray] = {}  # exam start page -> score per candidate
        self._probs: dict[int, np.ndarray] = {}  # exam start page -> probability per candidate
        self._by_elimination: dict[int, str] = {}  # exam start page -> its pick, made by elimination
        self._written: dict[int, np.ndarray | None] = {}  # exam start page -> its written group (_written_group)
        self._handwriting: dict[int, list[tuple[str, tuple]]] = {}
        # The printed templates (covers, sheets) and the splits they were
        # learned on, and each page's handwriting as a cover or as a sheet
        # under them (_extract).
        self._templates: dict[bool, _Template] = {}
        self._template_boundaries: set[int] = set()
        self._handwriting_cache: dict[tuple[int, bool], list[tuple[str, tuple]]] = {}
        self._marks_cache: dict[tuple, dict[str, list[tuple]]] = {}
        self.zone: list[float] | None = None  # learned cover name zone, page fractions
        # The groups' letters, each candidate's (an index into them, or
        # None), and each page's letter scores (None: no "Grupo" field).
        # Fewer than two letters: nothing to tell apart, no group term.
        letras_de = {i: group_letter(g) for i, g in (groups or {}).items()}
        self._group_letters = sorted({x for x in letras_de.values() if x})
        if len(self._group_letters) < 2:
            self._group_letters = []
        self._candidate_group = [self._group_letters.index(x) if (x := letras_de.get(i)) in self._group_letters
                                 else None for i in self._ids]

    def prepare(self, boundaries: list[int], total_pages: int, on_progress=None) -> None:
        """Scores every handwriting line for these splits ahead of time --
        the slow part with a scorer (one recogniser run per page) --
        reporting `on_progress(done, total)` per page. propose() then only
        scores lines it hasn't seen (after a split edit, a few)."""
        self._extract(boundaries, total_pages)
        paginas = sorted(self._handwriting)
        for k, p in enumerate(paginas, start=1):
            self._page_part_scores(p)
            if on_progress is not None:
                on_progress(k, len(paginas))

    def propose(self, boundaries: list[int], total_pages: int) -> Proposal:
        rangos = self._extract(boundaries, total_pages)
        por_parte = {p: self._page_part_scores(p) for p in self._handwriting}

        examenes = []
        for r in rangos:
            frentes = [p for p in r if p in por_parte]
            self._fronts[r.start] = frentes
            mejor_parte = np.max([por_parte[p] for p in frentes], axis=0) if frentes else np.zeros(len(self._parts))
            examenes.append(self._weights @ mejor_parte)
        self._scores = dict(zip(boundaries, examenes, strict=True))
        self._probs = {}
        if not boundaries or not self._ids:
            self.zone = None
            return Proposal(assignments=dict.fromkeys(boundaries), doubtful=set(boundaries))

        # The assignment is the likeliest one (each student once) and a pick
        # below DOUBTFUL_PROBABILITY is doubtful. Assigning from the
        # probabilities, not the raw scores, keeps the screen coherent: the
        # assigned student is normally the top suggestion (from the scores,
        # a pick could show "<1 %" next to a 70 % suggestion); measured: the
        # same accuracy either way.
        loglik = self._loglik(rangos, por_parte)
        if self._group_letters:
            loglik = loglik + self._group_loglik(rangos) / PROBABILITY_SCALE  # in nats, as read
        probs = sinkhorn(loglik)
        self._probs = dict(zip(boundaries, probs, strict=True))
        picks = hungarian_max(np.log(np.clip(probs, 1e-12, 1)))
        self._written = ({p: self._written_group(r) for p, r in zip(boundaries, rangos, strict=True)}
                         if self._group_letters else {})
        # Doubtful: under DOUBTFUL_PROBABILITY, or sure only by elimination
        # -- the exam's own evidence prefers another student (taken by an
        # exam where it reads better): the pick is then the best one LEFT,
        # however likely, not the name read (an exam whose name couldn't be
        # read went, sure, to a student who hadn't handed one in). Or the
        # group written on it, clearly, isn't the pick's (group_contradiction).
        mejores = np.argmax(loglik, axis=1)
        self._by_elimination = {p: self._ids[j] for e, (p, j) in enumerate(zip(boundaries, picks, strict=True))
                                if j is not None and mejores[e] != j}
        dudosas = {p for e, (p, j) in enumerate(zip(boundaries, picks, strict=True))
                   if j is None or probs[e, j] < DOUBTFUL_PROBABILITY or p in self._by_elimination
                   or self.group_contradiction(p, self._ids[j]) is not None}
        asignaciones = {p: (self._ids[j] if j is not None else None) for p, j in zip(boundaries, picks, strict=True)}
        self.zone = self._learn_zone([(p, j) for p, j in zip(boundaries, picks, strict=True)
                                      if j is not None and p not in dudosas])
        return Proposal(assignments=asignaciones, doubtful=dudosas)

    def name_page(self, page: int, id_alumno: str) -> int | None:
        """Where this student's name was read best in the exam starting at
        `page` (the assign screen opens an exam whose cover name zone is
        empty there: a name written only on an answer sheet). None: nothing read. Not a test of whether the cover
        carries the name: covers' handwriting often reads worse than the
        sheets' (01: a name plain on a cover scored 0 there, 91 on its
        sheet) -- the empty zone is measured from the ink instead."""
        j = self._index.get(id_alumno)
        frentes = self._fronts.get(page)
        if j is None or not frentes:
            return None
        puntos = {p: float(self._weights[j] @ self._page_part_scores(p)) for p in frentes}
        mejor = max(puntos, key=lambda p: puntos[p])
        return mejor if puntos[mejor] > 0 else None

    def marks_on_page(self, page: int, id_alumno: str | None) -> dict[str, list[tuple]]:
        """Where, on this page, this student's name was read -- each part's
        best handwriting line, if it scored NAME_BOX_SCORE or more -- and
        the "Grupo" field read for the group (with the course table): the
        assign screen frames them, as the models screen frames the model's
        words. Page fractions."""
        lineas = self._handwriting.get(page, [])
        # Kept per page, student and that page's handwriting (the same list
        # while its role and template stay): every plan response asks for
        # every exam's pages.
        clave = (page, id_alumno, id(lineas))
        if clave in self._marks_cache:
            return self._marks_cache[clave]
        marcas: dict[str, list[tuple]] = {}
        j = self._index.get(id_alumno) if id_alumno is not None else None
        if j is not None and lineas:
            self._page_part_scores(page)  # every line scored (cached)
            filas = np.array([self._line_scores[(page, tuple(caja))] for _, caja in lineas])
            mejores = {int(np.argmax(filas[:, k])) for k in np.flatnonzero(self._weights[j])
                       if filas[:, k].max() >= NAME_BOX_SCORE}
            if mejores:
                marcas["nombre"] = [tuple(lineas[i][1]) for i in sorted(mejores)]
        if self._group_letters and (grupo := group_display_box(self._lines.get(page, []))):
            marcas["grupo"] = [grupo]
        marcas = {k: [tuple(round(float(x), 4) for x in caja) for caja in v] for k, v in marcas.items()}
        self._marks_cache[clave] = marcas
        return marcas

    def best_free(self, page: int, taken: set[str]) -> str | None:
        """The likeliest (else best-scoring) student for this exam among
        those not taken (for the exam left without a student after a
        manual change)."""
        fila = self._ranking(page)
        if fila is None:
            return None
        for j in np.argsort(-fila):
            if self._ids[j] not in taken:
                return self._ids[j]
        return None

    def suggestions(self, page: int) -> list[str]:
        fila = self._ranking(page)
        if fila is None:
            return []
        return [self._ids[j] for j in np.argsort(-fila)[:SUGGESTIONS]]

    def probability(self, page: int, id_alumno: str) -> float | None:
        """P(this exam is this student) from the last proposal; None without
        probabilities (no scorer)."""
        fila = self._probs.get(page)
        if fila is None or id_alumno not in self._ids:
            return None
        return float(fila[self._ids.index(id_alumno)])

    def by_elimination(self, page: int, id_alumno: str) -> bool:
        """Whether this exam's pick in the last proposal, this student, was
        made by elimination: its own evidence prefers a student another
        exam took (the screen says so instead of "poco seguro")."""
        return self._by_elimination.get(page) == id_alumno

    def group_contradiction(self, page: int, id_alumno: str) -> str | None:
        """The group written on this exam (in the last proposal's splits),
        when it was read clearly (GROUP_CONTRADICTION) and isn't this
        student's -- the screen says so -- else None (nothing read clearly,
        no course table, a student without a group, or the same group)."""
        q = self._written.get(page)
        j = self._index.get(id_alumno)
        if q is None or j is None or q.max() < GROUP_CONTRADICTION:
            return None
        grupo = self._candidate_group[j]
        escrito = int(np.argmax(q))
        return self._group_letters[escrito] if grupo is not None and grupo != escrito else None

    # -- internals ------------------------------------------------------

    def _ranking(self, page: int):
        return self._probs.get(page, self._scores.get(page))

    def _extract(self, boundaries: list[int], total_pages: int) -> list[range]:
        """Learns the template for these splits and keeps each page's
        handwriting lines; returns each exam's page range."""
        portadas = set(boundaries)
        rangos = [range(inicio, boundaries[k + 1] if k + 1 < len(boundaries) else total_pages)
                  for k, inicio in enumerate(boundaries)]
        # One group per exam: its cover; all its answer sheets' lines.
        # Learned on the detected splits and kept while they stay close:
        # what's printed doesn't change because one split moved, and
        # learning compares every printed line with every other one -- with
        # 349 exams (07), seconds on every split edit. Learned again when
        # over TEMPLATE_RELEARN_SHARE of the splits differ (a badly split
        # stack fixed by hand).
        cambio = len(portadas ^ self._template_boundaries)
        if not self._templates or cambio > max(2, TEMPLATE_RELEARN_SHARE * len(portadas)):
            hojas = [[linea for p in r if p in self._lines and p != r.start for linea in self._lines[p]]
                     for r in rangos]
            self._templates = {
                True: self._template([self._lines[p] for p in boundaries if p in self._lines]),
                False: self._template(hojas),
            }
            self._template_boundaries = set(portadas)
            self._handwriting_cache = {}
            self._marks_cache = {}  # keyed by those lists' identity
        plantillas = self._templates
        self._handwriting = {}
        for p, ls in self._lines.items():
            clave = (p, p in portadas)
            if clave not in self._handwriting_cache:
                self._handwriting_cache[clave] = handwriting(ls, plantillas[clave[1]])
            self._handwriting[p] = self._handwriting_cache[clave]
        return rangos

    def _page_part_scores(self, page: int) -> np.ndarray:
        """Each name part's best score among this page's handwriting lines."""
        lineas = self._handwriting.get(page, [])
        if not lineas or not self._parts:
            return np.zeros(len(self._parts))
        nuevas = [caja for _, caja in lineas if (page, tuple(caja)) not in self._line_scores]
        if nuevas:
            for caja, fila in zip(nuevas, self._scorer.score(page, nuevas, self._parts), strict=True):
                self._line_scores[(page, tuple(caja))] = fila
        return np.max([self._line_scores[(page, tuple(caja))] for _, caja in lineas], axis=0)

    def _written_group(self, pages: range) -> np.ndarray | None:
        """The exam's distribution over the course's letters from what its
        pages read in the "Grupo" field (written_group): each reading right
        but for GROUP_PAGE_ERROR, the pages multiplied, the letters alike a
        priori. None: no page read a letter."""
        k = len(self._group_letters)
        leidas = [self._group_letters.index(x) for p in pages if p in self._lines
                  and (x := written_group(group_field_text(self._lines[p]), self._group_letters))]
        if not leidas:
            return None
        log_si, log_no = np.log1p(-GROUP_PAGE_ERROR), np.log(GROUP_PAGE_ERROR / max(k - 1, 1))
        log_q = np.full(k, log_no * len(leidas))
        for i in leidas:
            log_q[i] += log_si - log_no
        q = np.exp(log_q - log_q.max())
        return q / q.sum()

    def _group_loglik(self, rangos: list[range]) -> np.ndarray:
        """exams x candidates: the group term (group_term), from each exam's
        written letter (_written_group)."""
        return group_term([self._written_group(r) for r in rangos], self._candidate_group, len(self._group_letters))

    def _loglik(self, rangos: list[range], por_parte: dict[int, np.ndarray]) -> np.ndarray:
        """exams x candidates: each page's log-likelihood ratio for each
        candidate -- the cover: their parts' ratios summed; an answer sheet:
        the same, mixed with "this sheet shows no readable name"
        (SHEET_SHOWS_NAME) -- summed over the exam's pages."""
        miembro = (self._weights > 0).astype(float)
        log_si, log_no = np.log(SHEET_SHOWS_NAME), np.log1p(-SHEET_SHOWS_NAME)
        filas = []
        for r in rangos:
            total = np.zeros(len(self._ids))
            for p in r:
                if p not in por_parte:
                    continue
                if p == r.start:
                    total += miembro @ _llr(por_parte[p], LLR_COVER)
                else:
                    total += np.logaddexp(log_si + miembro @ _llr(por_parte[p], LLR_SHEET), log_no)
            filas.append(total)
        return np.vstack(filas)

    @staticmethod
    def _template(groups: list[list[OcrLine]]) -> _Template:
        return _Template(words=template_words(groups), lines=template_lines(groups)) if groups else _Template(set(), [])

    def _learn_zone(self, confident: list[tuple[int, int]]) -> list[float] | None:
        """The box around where the confident picks' names were found on
        the covers, plus a margin: the name field, for the assign screen to
        pre-draw. Template-agnostic: works for one "nombre y apellidos"
        field or two separate ones alike."""
        cajas = []
        for pagina, j in confident:
            lineas = self._handwriting.get(pagina, [])
            for parte in self._candidate_parts[j]:
                puntos = [fuzz.partial_ratio(parte, texto) for texto, _ in lineas]
                if puntos and max(puntos) >= ZONE_MATCH:
                    cajas.append(lineas[int(np.argmax(puntos))][1])
        if len(cajas) < 3:
            return None
        c = np.array(cajas)
        x0, y0 = np.quantile(c[:, 0], 0.1), np.quantile(c[:, 1], 0.1)
        x1, y1 = np.quantile(c[:, 2], 0.9), np.quantile(c[:, 3], 0.9)
        # With the course table, the "Grupo" field too: the zoom cut it off
        # when it sat beside or above the name.
        if self._group_letters:
            grupos = [caja for pagina, _ in confident if (caja := group_display_box(self._lines.get(pagina, [])))]
            if len(grupos) >= 3:
                g = np.array(grupos)
                x0, y0 = min(x0, np.quantile(g[:, 0], 0.1)), min(y0, np.quantile(g[:, 1], 0.1))
                x1, y1 = max(x1, np.quantile(g[:, 2], 0.9)), max(y1, np.quantile(g[:, 3], 0.9))
        izq, arriba, der, abajo = ZONE_MARGIN
        return [round(float(max(0.0, x0 - izq)), 4), round(float(max(0.0, y0 - arriba)), 4),
                round(float(min(1.0, x1 + der)), 4), round(float(min(1.0, y1 + abajo)), 4)]
