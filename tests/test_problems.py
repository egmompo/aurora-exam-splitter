"""Splitting by problem (core/problems.py): the list, the readings, the
block model and the statement's pages -- on made-up lines, probabilities
and pictures (the real stacks' measurement is in the private tests)."""

import numpy as np
import pytest

from aurora_exam_splitter.core.boundary_detector import OcrLine
from aurora_exam_splitter.core.problems import (
    SURE,
    SYMBOLS,
    BoxReader,
    FrontReading,
    ProblemListError,
    doubt,
    evidence,
    file_suffix,
    free_box,
    ink_crop,
    loose_start,
    numbers_read,
    posteriors,
    problem_set,
    read_front,
    statement_fronts,
    strict_start,
    template_label,
    two_problems,
    word_in,
)

# --- the list ---


def test_the_problems_their_names_and_files():
    conjunto = problem_set([["1"], [" 02 "], ["3"], ["4"], ["Bonus", "extra"]], [["1"], ["2"], ["4", "3"], ["bonus"]])
    assert conjunto.items == ["1", "2", "3", "4", "Bonus"]
    assert conjunto.names_of()["Bonus"] == ("Bonus", "extra")
    assert conjunto.files == (("1",), ("2",), ("3", "4"), ("Bonus",))  # each in the exam's order
    assert conjunto.file_of() == {"1": "1", "2": "2", "3": "3", "4": "3", "Bonus": "Bonus"}
    assert conjunto.suffixes() == {"1": "p1", "2": "p2", "3": "p3-p4", "Bonus": "bonus"}
    assert problem_set([["Cuestión"], ["1"]]).files == (("Cuestión",), ("1",))  # one file each


@pytest.mark.parametrize("nombres, archivos, mensaje", [
    ([["1"], ["2"], ["1"]], None, "«1» está repetido"),
    ([["Bonus"], ["2", "bonús"]], None, "repetido"),
    ([[str(n)] for n in range(1, 14)], None, "como mucho"),
    ([["0"]], None, "desde el 1"),
    ([["?"]], None, "no es un problema"),
    ([["1"], ["2"]], [["1"]], "en un archivo"),
    ([["1"], ["2"]], [["1", "2"], ["2"]], "en un archivo"),
    ("1-5", None, "Faltan"),
])
def test_problems_that_cant_be_used_say_why(nombres, archivos, mensaje):
    with pytest.raises(ProblemListError, match=mensaje):
        problem_set(nombres, archivos)


def test_a_problems_other_name_reads_as_it():
    """«bonus» or «extra» written in the box: the same problem."""
    lineas = [OcrLine("Problema: extra", (0.70, 0.03, 0.95, 0.05))]
    lectura = read_front(lineas, None, ["1", "bonus"], {"bonus": ("bonus", "extra")})
    assert lectura.free_box == "bonus"


def test_file_suffixes():
    assert [file_suffix(i) for i in ("3", "Cuestión", "Ludo bonus")] == ["p3", "cuestion", "ludo-bonus"]


# --- the free OCR's text ---


def _linea(texto, x0, y0, x1, y1):
    return OcrLine(texto, (x0, y0, x1, y1))


ETIQUETA = (0.80, 0.03, 0.89, 0.05)


def test_a_word_is_found_whole_or_by_its_start_or_end():
    assert word_in("Problema: LUDOBONUS", ["ludobonus"]) == "ludobonus"
    assert word_in("LUDOBOr", ["ludobonus"]) == "ludobonus"
    assert word_in("CUESTIÓN", ["Cuestión"]) == "Cuestión"
    assert word_in("Tema 1", ["ludobonus"]) is None


@pytest.mark.parametrize("lineas, leido", [
    ([_linea("Problema:5", 0.80, 0.03, 0.91, 0.05)], "5"),  # a digit against the label
    ([_linea("Problema:", *ETIQUETA), _linea("4", 0.91, 0.035, 0.93, 0.055)], "4"),  # right of it, same row
    ([_linea("Problema:", *ETIQUETA), _linea("u", 0.91, 0.035, 0.93, 0.055)], "4"),  # a 4 read as «u»
    ([_linea("Problema: LUDOBONUS", 0.79, 0.03, 0.99, 0.06)], "ludobonus"),
    ([_linea("Problema:", *ETIQUETA), _linea("9", 0.91, 0.035, 0.93, 0.055)], None),  # not in the list
    ([_linea("Problema:", *ETIQUETA), _linea("4", 0.91, 0.10, 0.93, 0.12)], None),  # another row
    ([_linea("Grupo: 3", 0.80, 0.06, 0.88, 0.08)], None),  # no label
])
def test_the_box_as_the_free_ocr_read_it(lineas, leido):
    assert free_box(lineas, ["1", "2", "3", "4", "5", "ludobonus"]) == leido


def test_the_template_label_is_where_it_reads_alone():
    paginas = {0: [_linea("Problema:", *ETIQUETA)], 2: [_linea("Problema:", 0.80, 0.03, 0.89, 0.06)],
               4: [_linea("Problema:5", 0.80, 0.03, 0.95, 0.05)]}  # runs on: left out
    assert template_label(paginas) == pytest.approx((0.80, 0.03, 0.89, 0.055))
    assert template_label({0: [_linea("Nombre:", 0.3, 0.06, 0.4, 0.08)]}) is None


LISTA = ["Cuestión", "1", "2", "3"]


@pytest.mark.parametrize("texto, x0, leido", [
    ("Problema 3", 0.05, ("3", True)),
    ("Ejercicio 2.", 0.05, ("2", True)),
    ("3) a) Sea", 0.05, ("3", False)),  # a bare number: maybe a part's
    ("③ a)", 0.05, ("3", False)),
    ("CUESTIÓN", 0.05, ("Cuestión", True)),
    ("Tema 1", 0.05, None),  # a part's title, not the problem
    ("Problema 3", 0.40, None),  # not at the left margin
    ("a) Sea x = 4", 0.05, None),
])
def test_the_answers_first_line_as_a_marker(texto, x0, leido):
    lineas = [_linea(texto, x0, 0.12, x0 + 0.3, 0.15), _linea("2", 0.05, 0.17, 0.07, 0.19)]
    assert strict_start(lineas, LISTA) == leido


def test_the_loose_reading_takes_more_lines():
    lineas = [_linea("a) Sea x", 0.05, 0.12, 0.3, 0.14), _linea("2.", 0.05, 0.15, 0.07, 0.17)]
    assert strict_start(lineas, LISTA) is None
    assert loose_start(lineas, LISTA) == "2"
    assert loose_start([_linea("Cuestion :", 0.05, 0.12, 0.3, 0.14)], LISTA) == "Cuestión"
    assert loose_start([_linea("7)", 0.05, 0.12, 0.08, 0.14)], LISTA) is None  # not in the list


# --- the box crop ---


def test_ink_crop_keeps_the_handwriting_and_drops_the_printed_box():
    caja = np.full((60, 200, 3), 255, dtype=np.uint8)
    caja[5, :] = caja[55, :] = 0  # the printed box's lines
    caja[:, 2] = 0
    vacia = caja.copy()
    caja[15:45, 90:96] = (40, 60, 200)  # a blue «1»
    recorte = ink_crop(caja)
    assert recorte is not None and recorte.shape[1] < 100
    assert (recorte[..., 2] > 150).any() and (recorte.min(axis=2) == 255).sum() > 0
    assert ink_crop(vacia) is None


def test_each_item_is_scored_against_the_whole_box():
    """Like a name against a line: «4» with its look-alikes (a handwritten 4
    read as «u»), «bonus» letter by letter -- and the whole box must read
    as the item (one stroke isn't a «1»)."""
    from aurora_exam_splitter.core.problems import item_scores

    clases = ["<blank>", "u", "4", "1", "l", "b", "o", "n", "s", "x"]
    lector = BoxReader(clases)

    def marcos(*letras):
        filas = []
        for c in letras:
            f = np.full(len(clases), 0.01, dtype=np.float32)
            f[clases.index(c)] = 0.9
            filas.append(f / f.sum())
        return lector.symbols(np.array(filas))

    items = ["1", "4", "bonus"]
    cuatro = item_scores(marcos("<blank>", "u", "<blank>"), items)
    assert cuatro[1] > 90 and cuatro[0] < 50 and cuatro[2] < 50
    bonus = item_scores(marcos("<blank>", "b", "o", "n", "u", "s", "<blank>"), items)
    assert bonus[2] > 90 and bonus[1] < 50 and bonus[0] < 50
    # a «1» stroke beside a «4»: the whole box isn't a 1
    assert item_scores(marcos("l", "<blank>", "4", "<blank>"), items)[0] < 50


def _box(item, items=None, confianza=0.95):
    """A box crop's scores as if `item` were written clearly: 100 for it,
    100 x (1 - confianza) for the others."""
    items = items or ITEMS
    return tuple(100.0 if x == item else 100 * (1 - confianza) for x in items)


# --- the model ---


def _lectura(caja=None, estricto=None, explicito=False, suelto=None, confianza=0.95, libre=None):
    return FrontReading(crop=caja, crop_scores=_box(caja, confianza=confianza) if caja else None, free_box=libre,
                        strict_start=estricto, explicit_start=explicito, loose_start=suelto)


ITEMS = ["1", "2", "3", "4", "5"]


def _post(*lecturas):
    """(problem, its probability, the doubt) per front."""
    return [(ITEMS[int(q.argmax())], float(q.max()), doubt(r, q))
            for r, q in zip(lecturas, posteriors([evidence(r, ITEMS) for r in lecturas]), strict=True)]


def test_problems_read_clearly_out_of_order_come_out_right():
    # a box filled clearly: the crop and the free OCR both read it. Every
    # problem right; a jump back to a lower number may still be a look
    # (0.88: the transitions are fitted on exams nearly always in order)
    resultado = _post(*(_lectura(caja=d, libre=d) for d in "31425"))
    assert [p for p, _, _ in resultado] == list("31425")
    assert sum(duda is not None for _, _, duda in resultado) <= 1


def test_one_reading_alone_out_of_order_is_a_look():
    resultado = _post(*(_lectura(caja=d) for d in "31425"))
    assert any(duda == "poco seguro" for _, _, duda in resultado)


def test_a_front_with_nothing_read_gets_no_problem_however_likely():
    resultado = _post(_lectura(caja="1", libre="1"), _lectura(), _lectura(caja="3", libre="3"))
    assert resultado[1][0] == "2"  # between 1 and 3: the next one, likeliest...
    assert resultado[1][1] >= SURE and resultado[1][2] == "sin problema"  # ...yet no guess: right 1 in 8
    assert resultado[0][2] is None and resultado[2][2] is None


def test_a_continuation_sheet_follows_its_problem():
    # the box filled again on the continuation: the same problem, sure
    resultado = _post(*(_lectura(caja=d, libre=d) for d in "1223"))
    assert [(p, duda) for p, _, duda in resultado] == [("1", None), ("2", None), ("2", None), ("3", None)]


def test_the_box_and_the_answer_disagreeing_is_always_a_look():
    acuerdo = _post(_lectura(caja="1", libre="1"), _lectura(caja="2", confianza=0.5, estricto="2"))
    assert acuerdo[1][:1] == ("2",) and acuerdo[1][2] is None
    desacuerdo = _post(_lectura(caja="1", libre="1"), _lectura(caja="3", confianza=0.5, estricto="2"))
    assert desacuerdo[1][2] == "distintos"
    # an explicit marker against the box: two problems, not a disagreement
    dos = _lectura(caja="1", libre="1", estricto="2", explicito=True)
    assert two_problems(dos) == ("2", "1") and _post(dos)[0][2] is None


def test_two_problems_need_an_explicit_marker_in_the_answer():
    assert two_problems(_lectura(caja="1", estricto="Cuestión", explicito=True)) == ("Cuestión", "1")
    assert two_problems(_lectura(caja="1", estricto="3", explicito=False)) is None  # «3)»: maybe a part
    assert two_problems(_lectura(caja="1", estricto="1", explicito=True)) is None
    assert two_problems(_lectura(estricto="1", explicito=True)) is None


def test_without_a_list_the_numbers_read_in_two_exams_or_more():
    examenes = [[_lectura(caja=d) for d in "123"], [_lectura(caja=d) for d in "1234"], [_lectura(caja="9")]]
    assert numbers_read(examenes) == ["1", "2", "3"]  # the 4 in one exam, the 9 a one-off


def test_many_problems_stay_fast():
    import time

    items = [str(i) for i in range(1, 13)]
    lecturas = [evidence(FrontReading(str(d), _box(str(d), items), str(d), None, False, None), items)
                for d in (1, 2, 2, 3, 5, 4, 6, 7, 8, 9, 10, 11, 12)]
    inicio = time.perf_counter()
    resultado = posteriors(lecturas)
    assert time.perf_counter() - inicio < 2
    assert [items[int(q.argmax())] for q in resultado] == ["1", "2", "2", "3", "5", "4", "6", "7", "8", "9", "10",
                                                            "11", "12"]


# --- the statement's pages ---


def _unidad(v):
    v = v - v.mean()
    return v / np.linalg.norm(v)


def test_the_statements_fronts_are_those_alike_in_nearly_every_exam():
    rng = np.random.default_rng(0)
    portada, enunciado = _unidad(rng.standard_normal(200)), _unidad(rng.standard_normal(200))

    def parecida(base):
        v = _unidad(base + 0.02 * rng.standard_normal(200))
        return v, _unidad(v[::-1].copy())

    def respuesta():
        v = _unidad(rng.standard_normal(200))
        return v, _unidad(v[::-1].copy())

    examenes = [[parecida(portada), parecida(enunciado), respuesta(), respuesta()] for _ in range(9)]
    examenes.append([parecida(portada), respuesta(), respuesta()])  # its second statement sheet missing
    girada = parecida(enunciado)
    examenes[3][1] = (girada[1], girada[0])  # scanned upside down: alike turned
    assert statement_fronts(examenes) == [2] * 9 + [1]
    # Two exams: nothing to compare -- the cover's sheet; three: compared
    assert statement_fronts(examenes[:2]) == [1, 1]
    assert statement_fronts(examenes[:3]) == [2, 2, 2]


def test_a_front_is_read_again_for_another_list_without_its_crop():
    from aurora_exam_splitter.core.problems import read_front

    lineas = [_linea("Problema: LUDOBONUS", 0.79, 0.03, 0.99, 0.06)]

    def simbolos(*letras):
        q = np.full((len(letras), len(SYMBOLS) + 2), 0.002, dtype=np.float32)
        for k, c in enumerate(letras):
            q[k, 0 if c == " " else SYMBOLS.index(c) + 1] = 0.9
        return (q / q.sum(axis=1, keepdims=True)).astype(np.float16)

    uno = simbolos(" ", "1", " ")
    assert read_front(lineas, uno, ["1", "2"]).box == "1"  # without the word: the crop's 1
    lectura = read_front(lineas, uno, ["1", "2", "ludobonus"])
    assert lectura.free_box == "ludobonus" and lectura.crop == "1"
    assert read_front(lineas, uno, ["2", "3"]).crop is None  # not in the list: nothing clear
    assert read_front(lineas, None, ["1", "2"]).crop_scores is None  # no ink
