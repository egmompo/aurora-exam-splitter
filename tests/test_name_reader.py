"""Reading handwritten names (core/name_reader.py), on synthetic OCR lines:
the template, the Hungarian assignment, Sinkhorn probabilities, and
NameReader with a stand-in scorer (fuzzy matching of each line's OCR text,
on the same 0..100 scale as the app's CtcLineScorer)."""

import itertools

import numpy as np
import pytest
from rapidfuzz import fuzz

from aurora_exam_splitter.core.boundary_detector import OcrLine
from aurora_exam_splitter.core.name_reader import (
    DOUBTFUL_PROBABILITY,
    NameReader,
    group_display_box,
    group_field_text,
    group_letter,
    group_term,
    handwriting,
    hungarian_max,
    name_parts,
    normalize,
    sinkhorn,
    template_lines,
    template_words,
    written_group,
)


def _fuerza_bruta(scores):
    n, m = scores.shape
    if n <= m:
        mejor = max(itertools.permutations(range(m), n), key=lambda cols: sum(scores[i, c] for i, c in enumerate(cols)))
        return sum(scores[i, c] for i, c in enumerate(mejor))
    return _fuerza_bruta(scores.T)


@pytest.mark.parametrize("forma", [(1, 1), (3, 3), (4, 6), (6, 4), (5, 5), (2, 7)])
def test_hungarian_matches_brute_force(forma):
    rng = np.random.default_rng(sum(forma))
    for _ in range(20):
        scores = rng.integers(0, 100, size=forma).astype(float)
        picks = hungarian_max(scores)
        usados = [j for j in picks if j is not None]
        assert len(usados) == len(set(usados)) == min(forma)  # distinct columns, as many as possible
        total = sum(scores[i, j] for i, j in enumerate(picks) if j is not None)
        assert total == pytest.approx(_fuerza_bruta(scores))


def test_normalize_and_name_parts():
    assert normalize("Íñigo  Sáenz-Díez") == "inigo saenz diez"
    assert name_parts("Louis de Broglie Dieppe") == ["louis", "broglie", "dieppe"]
    assert name_parts("Li Wu") == ["li", "wu"]  # only short parts: they still count


def _linea(texto, y=0.18, x0=0.3, x1=0.8):
    return OcrLine(text=texto, box=(x0, y - 0.01, x1, y + 0.01))


def test_a_name_repeated_on_one_exams_sheets_is_not_template():
    # One student's name on all of their own answer sheets: one group.
    hojas_de_un_examen = [[_linea("Apellidos: Planck Born", 0.03) for _ in range(5)]]
    otro = [[_linea("Apellidos: Ruiz Gómez", 0.03)]]
    assert "planck" not in template_words(hojas_de_un_examen + otro)
    assert "apellidos" in template_words(hojas_de_un_examen + otro)


def test_template_is_learned_and_stripped_even_glued_to_handwriting():
    # Realistic full names: with very short ones the label dominates the
    # line and "label + name" lines look alike (a known limit).
    nombres = ("Ana Ruiz Gómez", "Max Planck Born", "Eva Sanz Prieto", "Juan Gil Herrero")
    paginas = [
        [_linea("UNIVERSIDAD", 0.02), _linea("ASIGNATURA DE EJEMPLO", 0.04), _linea(f"NOMBRE Y APELLIDOS: {n}")]
        for n in nombres
    ]
    palabras = template_words(paginas)
    assert {"universidad", "nombre", "apellidos"} <= palabras
    assert "ruiz" not in palabras
    lineas = template_lines(paginas)
    plantilla = type("T", (), {})  # a _Template stand-in: words, lines, long_words
    plantilla.words, plantilla.lines = palabras, lineas
    plantilla.long_words = sorted((w for w in palabras if len(w) >= 4), key=len, reverse=True)
    plantilla.short_words = sorted((w for w in palabras if len(w) < 4), key=len, reverse=True)
    # The printed lines go, the label in front of the name goes, the name stays.
    assert [t for t, _ in handwriting(paginas[0], plantilla)] == ["anaruizgomez"]
    glued = [_linea("NOMBREYAPELLIDOSLouis"), _linea("x=2y+3"), _linea("NOMBRE Y APELLIDOS: Ydelambre")]
    # A short printed word ("y") only goes when a printed word follows it.
    assert [t for t, _ in handwriting(glued, plantilla)] == ["louis", "ydelambre"]


# Invented, after physicists and engineers: never a real student's name.
ALUMNOS = [
    ("1", "Louis de Broglie Dieppe"),
    ("2", "Mariola Castellano Iglesias"),
    ("3", "Enrico Fermi Roma"),
    ("4", "Gustav Robert Kirchhoff"),
    ("5", "Adolfo Sánchez Prieto"),  # in Moodle, didn't sit the exam
]


class _PuntuadorFalso:
    """Stands in for ctc_scorer.CtcLineScorer (same interface and 0..100
    scale): each name part fuzzy-matched against the OCR text of the line
    at that box, instead of the recogniser's character probabilities."""

    def __init__(self, paginas):
        self._texto = {(p, tuple(linea.box)): normalize(linea.text) for p, ls in paginas.items() for linea in ls}

    def score(self, page, boxes, parts):
        return np.array(
            [[fuzz.partial_ratio(parte, self._texto[(page, tuple(caja))]) for parte in parts] for caja in boxes]
        ).reshape(len(boxes), len(parts))


def _lector(paginas, alumnos=None):
    return NameReader(paginas, ALUMNOS if alumnos is None else alumnos, _PuntuadorFalso(paginas))


def _paginas(escritos):
    """Exams of 4 pages (2 fronts: cover + answer sheet), mangled names as
    OCR reads handwriting, on a printed template."""
    lineas = {}
    for k, (portada, hoja) in enumerate(escritos):
        lineas[4 * k] = [_linea("UNIVERSIDAD", 0.02), _linea("PRUEBA CORTA GRADO", 0.06),
                         _linea(f"NOMBRE Y APELLIDOS: {portada}", 0.18, 0.25, 0.85)]
        lineas[4 * k + 2] = [_linea(f"Apellidos: {hoja}", 0.03, 0.4, 0.9), _linea("dy/dx = y+1", 0.2)]
    return lineas


def test_propose_reads_mangled_names_and_assigns_each_student_once():
    escritos = [
        ("LouisdeBrogle", "Be Brogli D iepe"),
        ("Mariola Castellanos", "Castelano lglesias"),
        ("Enric\\oFerm Rma", "Enrjco Fermy Roma"),
        ("Gustav Robert Kirchhoff", "Robert Kirchhof0"),
    ]
    lector = _lector(_paginas(escritos))
    propuesta = lector.propose([0, 4, 8, 12], 16)
    assert propuesta.assignments == {0: "1", 4: "2", 8: "3", 12: "4"}
    assert lector.suggestions(8)[0] == "3"
    # The exam left without a student after a manual change gets its best free one.
    assert lector.best_free(0, taken={"1", "2", "3", "4"}) == "5"
    assert lector.best_free(0, taken={"2", "3", "4"}) == "1"


def test_name_page_says_where_the_name_was_read():
    """For the assign screen: the page where a student's name matches best
    -- a name written only on the answer sheet
    points there."""
    escritos = [
        ("Louis de Broglie Dieppe", "Broglie Dieppe"),
        ("", "Mariola Castellano Iglesias"),  # nothing on the cover
        ("Enrico Fermi Roma", "Fermi Roma"),
        ("Gustav Robert Kirchhoff", "Robert Kirchhoff"),
    ]
    lector = _lector(_paginas(escritos))
    propuesta = lector.propose([0, 4, 8, 12], 16)
    assert lector.name_page(0, propuesta.assignments[0]) == 0
    assert lector.name_page(4, propuesta.assignments[4]) == 6
    assert lector.name_page(4, "nadie") is None


def test_split_edits_keep_the_learned_template_until_many_splits_change():
    """Learning the printed template compares every printed line with every
    other one (seconds with 349 exams, on every split edit): a few split
    edits keep it; a stack whose splits changed a lot learns it again."""
    escritos = [(n, n) for _, n in ALUMNOS[:4]]
    lector = _lector(_paginas(escritos))
    lector.propose([0, 4, 8, 12], 16)
    plantillas = lector._templates
    lector.propose([0, 4, 8], 16)  # one split removed
    lector.propose([0, 4, 8, 12], 16)  # and back
    assert lector._templates is plantillas
    assert lector.propose([0, 4, 8, 12], 16).assignments == {0: "1", 4: "2", 8: "3", 12: "4"}
    lector.propose([0], 16)  # three of four gone: learned again
    assert lector._templates is not plantillas


def test_unreadable_exam_is_doubtful_and_clear_ones_are_not():
    escritos = [
        ("Louis de Broglie Dieppe", "Broglie Dieppe"),
        ("Mariola Castellano Iglesias", "Castellano Iglesias"),
        ("xq", "zz"),  # nothing legible
        ("Gustav Robert Kirchhoff", "Robert Kirchhoff"),
    ]
    propuesta = _lector(_paginas(escritos)).propose([0, 4, 8, 12], 16)
    assert 8 in propuesta.doubtful
    assert {0, 4, 12}.isdisjoint(propuesta.doubtful)


def test_learned_zone_covers_where_the_confident_names_were_written():
    escritos = [(n, n) for _, n in ALUMNOS[:4]]
    lector = _lector(_paginas(escritos))
    lector.propose([0, 4, 8, 12], 16)
    x0, y0, x1, y1 = lector.zone
    assert x0 < 0.25 and x1 > 0.85 and y0 < 0.17 and y1 > 0.19  # the name line (0.25-0.85, y 0.17-0.19) + margin
    assert y1 < 0.25  # inside the header crop the assign screen shows


def test_no_candidates_or_no_splits_gives_an_empty_proposal():
    assert _lector({}).propose([], 10).assignments == {}
    propuesta = _lector(_paginas([("a", "b")]), alumnos=[]).propose([0], 4)
    assert propuesta.assignments == {0: None} and propuesta.doubtful == {0}


# ---------------------------------------------------------------------------
# Sinkhorn: exams x students -> probabilities
# ---------------------------------------------------------------------------


def test_each_exam_sums_to_one_and_each_student_to_at_most_one():
    rng = np.random.default_rng(7)
    for n, m in ((3, 3), (4, 9), (6, 78)):
        p = sinkhorn(rng.normal(0, 3, size=(n, m)))
        assert p.shape == (n, m)
        assert np.allclose(p.sum(axis=1), 1, atol=1e-6)
        assert np.all(p.sum(axis=0) <= 1 + 1e-6)
        assert np.all(p >= 0)


def test_clear_evidence_is_near_certain_and_a_tie_stays_even():
    claro = np.array([[10.0, 0.0], [0.0, 10.0]])
    assert np.allclose(sinkhorn(claro), np.eye(2), atol=1e-3)
    empate = np.array([[5.0, 5.0], [5.0, 5.0]])  # two exams, two students, no way to tell
    assert np.allclose(sinkhorn(empate), 0.5, atol=1e-6)


def test_two_exams_wanting_the_same_student_share_it():
    # Both exams look like student 0; student 1 is a weak second for both.
    p = sinkhorn(np.array([[6.0, 1.0], [6.0, 1.0]]))
    assert np.allclose(p[:, 0].sum(), 1, atol=1e-6)  # one student, at most one exam
    assert np.all(p[:, 0] < DOUBTFUL_PROBABILITY)  # neither can be sure


def test_extra_moodle_students_take_the_absent_mass():
    # One exam, three students with neutral evidence: an absent student is
    # as likely as one who sat it, so no-one gets more than its share.
    p = sinkhorn(np.zeros((1, 3)))
    assert np.allclose(p, 1 / 3, atol=1e-6)
    # Strong evidence for one of them still wins.
    p = sinkhorn(np.array([[6.0, 0.0, 0.0]]))
    assert p[0, 0] > 0.99


# ---------------------------------------------------------------------------
# Class groups: the letter written in the "Grupo" field, as evidence.
# ---------------------------------------------------------------------------


def test_group_letter_is_the_standalone_capital():
    assert group_letter("GRADO-1-C - Anual") == "C"
    assert group_letter("GRADO-2-C - Sem. 1") == "C"
    assert group_letter("2B") == "B"  # course number and letter: the letter
    assert group_letter("Matriculados Sin Grupo de Clase") is None


def test_the_group_field_is_what_was_read_after_its_label():
    etiqueta = _linea("Grupo: 2º", 0.05, 0.6, 0.8)
    otra = _linea("C", 0.05, 0.81, 0.85)  # written apart, just to its right
    lejos = _linea("Problema 2", 0.05, 0.1, 0.3)
    assert group_field_text([lejos, otra, etiqueta]) == "2º C"
    assert group_field_text([lejos]) is None


def test_the_written_group_is_a_lone_letter_after_the_year():
    letras = list("ABCDEFG")
    for leido, letra in [("G", "G"), ("2ºC", "C"), ("2°C", "C"), ("2C GFIS", "C"), ("20A", "A"), ("1oE", "E"),
                         ("ZE", "E"), ("c", "C"), ("É", "E"), ("26", "G"), ("8", "B"), ("1°G1TI-C", "C")]:
        assert written_group(leido, letras) == letra, leido
    for leido in ["", "2", "20", "GFIS", "AE GFIS", None]:
        assert written_group(leido, letras) is None, leido
    assert written_group("H", letras) is None  # not one of the course's groups


def test_the_group_frame_is_the_label_and_the_short_piece_after_it():
    """For the assign screen's frame: a long line just right of the label
    (01: the name's line) is not the group; a short piece is."""
    etiqueta = _linea("GRUPO:", 0.18, 0.11, 0.18)
    letra = _linea("C", 0.18, 0.19, 0.21)
    nombre = _linea("NOMBRE Y APELLIDOS: Marie Curie", 0.18, 0.2, 0.7)
    assert group_display_box([etiqueta, nombre]) == pytest.approx((0.11, 0.17, 0.22, 0.19))  # the label + room
    assert group_display_box([etiqueta, letra, nombre]) == pytest.approx((0.11, 0.17, 0.22, 0.19))
    assert group_display_box([nombre]) is None


def test_marks_frame_where_each_name_part_was_read():
    """The assign screen frames each part's best line, when it matched well:
    the name on its sheet (separate words), nothing for junk."""
    escritos = [("Louis de Broglie Dieppe", "Broglie Dieppe"), ("xq", "zz")]
    paginas = _paginas(escritos)
    lector = _lector(paginas)
    propuesta = lector.propose([0, 4], 8)
    marcas = lector.marks_on_page(2, propuesta.assignments[0])
    assert marcas["nombre"] == [pytest.approx(paginas[2][0].box, abs=1e-4)]  # "Apellidos: Broglie Dieppe"
    assert "grupo" not in marcas  # no course table
    assert lector.marks_on_page(6, propuesta.assignments[0]) == {}  # junk: nothing framed
    assert lector.marks_on_page(2, None) == {}


def test_group_term_rewards_the_read_group_and_is_bounded():
    q = np.array([0.98, 0.01, 0.01])  # clearly an "A"
    r = group_term([q, None], [0, 1, None], 3)
    assert r[0, 0] > 0 > r[0, 1]  # its group gains, another loses
    assert r[0, 2] == 0  # a student without a group: nothing to compare
    assert np.all(r[1] == 0)  # nothing read on that exam
    assert r[0, 0] < np.log(3) and r[0, 1] > np.log(0.05 / 2 * 3) - 0.1  # never more than the writing allows


def _con_grupo(letras: str, hojas: int) -> dict:
    """Exams written "Ernest Rutherford", each with the group it wrote on
    its cover and `hojas` answer sheets."""
    paginas = {}
    largo = 2 * (hojas + 1)
    for k, letra in enumerate(letras):
        paginas[largo * k] = [_linea("NOMBRE: Ernest Rutherford", 0.18, 0.25, 0.6),
                              _linea(f"Grupo: {letra}", 0.18, 0.65, 0.8)]
        for h in range(1, hojas + 1):
            paginas[largo * k + 2 * h] = [_linea("Apellidos: Rutherford", 0.03, 0.4, 0.7),
                                          _linea(f"Grupo: 2º{letra}", 0.03, 0.75, 0.9)]
    return paginas


def test_the_written_group_tells_two_alike_names_apart():
    """Two students both written as "Ernest Rutherford": the names alone can't
    tell the exams apart (doubtful); the group each wrote (B, then A) can,
    with Moodle's groups -- sure once enough of its pages read it (one
    page's reading is wrong now and then, GROUP_PAGE_ERROR)."""
    alumnos = [("1", "Ernest Rutherford Nelson"), ("2", "Ernest Rutherford Brightwater")]
    grupos = {"1": "GRADO-1-A - Anual", "2": "GRADO-1-B - Anual"}
    paginas = _con_grupo("BA", 1)
    sin = NameReader(paginas, alumnos, _PuntuadorFalso(paginas)).propose([0, 4], 8)
    assert sin.doubtful == {0, 4}

    con = NameReader(paginas, alumnos, _PuntuadorFalso(paginas), groups=grupos).propose([0, 4], 8)
    assert con.assignments == {0: "2", 4: "1"}  # B -> Brightwater, A -> Nelson
    assert con.doubtful == {0, 4}  # two pages each: likely, not sure

    paginas = _con_grupo("BA", 3)
    con = NameReader(paginas, alumnos, _PuntuadorFalso(paginas), groups=grupos).propose([0, 8], 16)
    assert con.assignments == {0: "2", 8: "1"} and con.doubtful == set()


def test_a_pick_whose_written_group_is_another_is_doubtful():
    """The names read plainly, but the group written clearly on every page
    isn't the student's: amber, and the screen gets the letter read."""
    alumnos = [("1", "Marie Curie Sklodowska"), ("2", "Enrico Fermi Roma")]
    grupos = {"1": "GRADO-1-A - Anual", "2": "GRADO-1-B - Anual"}
    paginas = {}
    for k, (nombre, letra) in enumerate([("Marie Curie Sklodowska", "B"), ("Enrico Fermi Roma", "B")]):
        for h in range(4):
            paginas[8 * k + 2 * h] = [_linea(f"NOMBRE: {nombre}", 0.18, 0.25, 0.6),
                                      _linea(f"Grupo: {letra}", 0.18, 0.65, 0.8)]
    lector = NameReader(paginas, alumnos, _PuntuadorFalso(paginas), groups=grupos)
    propuesta = lector.propose([0, 8], 16)
    assert propuesta.assignments == {0: "1", 8: "2"}  # the names win: never a filter
    assert propuesta.doubtful == {0}
    assert lector.group_contradiction(0, "1") == "B" and lector.group_contradiction(8, "2") is None
    sin = NameReader(paginas, alumnos, _PuntuadorFalso(paginas)).propose([0, 8], 16)
    assert sin.doubtful == set()  # without the course table: nothing to compare



class _PuntuadorFijo:
    """A scorer with the scores given per page and name part (0 for any
    part not given): what was read on each page, stated outright."""

    def __init__(self, por_pagina):
        self._puntos = por_pagina

    def score(self, page, boxes, parts):
        fila = [self._puntos.get(page, {}).get(parte, 0) for parte in parts]
        return np.array([fila for _ in boxes], dtype=float).reshape(len(boxes), len(parts))


def _examenes(n, hojas):
    """n exams of a cover and `hojas` answer sheets, each page with one line
    of its own handwriting (what the scorer scores)."""
    paso = 2 * (hojas + 1)
    azar = np.random.default_rng(0)
    lineas = {p: [_linea("".join(azar.choice(list("bcdfghjklmnpqrstvwxz"), 12)), 0.2)]
              for p in range(0, n * paso, 2)}
    return lineas, paso


def test_sheets_where_no_name_is_readable_dont_punish_long_names():
    """A long exam whose sheets show no readable name (tiny or faint
    writing): each sheet weighs the same for every student, so the cover
    decides -- a four-part name read there in part doesn't lose to a short
    one read nowhere (summing each missing part's ratio on every sheet
    punished a name once per part per sheet)."""
    alumnos = [("1", "Iker Parejo Ortega Zabala"), ("2", "Ana Paz")]
    lineas, _ = _examenes(1, hojas=8)
    puntos = {0: {"iker": 90, "parejo": 60, "zabala": 50}}  # the cover, in part; the sheets: nothing
    lector = NameReader(lineas, alumnos, _PuntuadorFijo(puntos))
    assert lector.propose([0], 18).assignments == {0: "1"}
    assert lector.probability(0, "1") > 0.9


def test_a_pick_made_only_by_elimination_is_doubtful():
    """Two exams; the second's name reads poorly, and what it has resembles
    the first exam's student (who reads clearly there): the second gets the
    best student LEFT -- likely, everyone else being taken, but not what its
    own pages say: doubtful, never sure."""
    alumnos = [("1", "Louis de Broglie Dieppe"), ("2", "Mariola Castellano Iglesias")]
    lineas, paso = _examenes(2, hojas=1)
    puntos = {0: {"louis": 95, "broglie": 95, "dieppe": 95}, paso: {"louis": 45, "broglie": 40}}
    lector = NameReader(lineas, alumnos, _PuntuadorFijo(puntos))
    propuesta = lector.propose([0, paso], 2 * paso)
    assert propuesta.assignments == {0: "1", paso: "2"}
    assert lector.probability(paso, "2") > 0.9  # likely by elimination...
    assert propuesta.doubtful == {paso}  # ...yet doubtful
    assert lector.by_elimination(paso, "2") and not lector.by_elimination(paso, "1")
    assert not lector.by_elimination(0, "1")
