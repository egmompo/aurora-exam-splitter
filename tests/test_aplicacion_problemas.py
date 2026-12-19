"""The problems screen's actions (web/aplicacion/problemas.py) on a made-up
run: the plan, the OCR lines and the box readings set directly -- no OCR."""

import numpy as np
import pytest

from aurora_exam_splitter.core.boundary_detector import OcrLine
from aurora_exam_splitter.core.split_plan import NoReading, SplitPlan
from aurora_exam_splitter.web.aplicacion import deshacer, problemas
from aurora_exam_splitter.web.aplicacion.comun import Rechazo
from aurora_exam_splitter.web.state import AppState

# Four exams of 8 pages: a cover sheet (pages 0-1) and three answer sheets.
CORTES = [0, 8, 16, 24]
TOTAL = 32
ETIQUETA = (0.80, 0.03, 0.89, 0.05)


def _aspecto(rng, base=None):
    v = base + 0.02 * rng.standard_normal(100) if base is not None else rng.standard_normal(100)
    v = v - v.mean()
    v = v / np.linalg.norm(v)
    return v, v[::-1].copy()


@pytest.fixture
def state():
    s = AppState()
    s.plan = SplitPlan(total_pages=TOTAL, boundaries=CORTES, roster=[], proposer=NoReading())
    s.problemas = ["1", "2", "3"]
    rng = np.random.default_rng(1)
    portada = rng.standard_normal(100)
    for inicio in CORTES:
        s.huellas_portada[inicio], s.huellas_giradas[inicio] = _aspecto(rng, portada)
        for k, p in enumerate(range(inicio + 2, inicio + 8, 2), start=1):
            s.huellas_portada[p], s.huellas_giradas[p] = _aspecto(rng)
            s.lineas_paginas[p] = [OcrLine("Problema:", ETIQUETA)]
            s.cajas_problema[p] = (str(k), 0.97)  # every box clear: 1, 2, 3
        s.cajas_problema[inicio] = (None, 0.0)
    # Exam 2's last sheet: nothing in the box, nothing at the answer's start
    s.cajas_problema[22] = (None, 0.0)
    yield s
    s.cleanup()


def _hojas(datos, inicio):
    return next(e for e in datos["examenes"] if e["inicio"] == inicio)["hojas"]


def test_each_sheets_problem_and_the_statement(state):
    datos = problemas.vista(state)
    assert datos["lista"] == ["1", "2", "3"]
    examen = next(e for e in datos["examenes"] if e["inicio"] == 0)
    assert [(e["pagina"], e["destino"]) for e in examen["enunciado"]] == [(0, "Enunciado")]
    assert [(h["pagina"], h["problemas"], h["duda"]) for h in examen["hojas"]] == [
        (2, ["1"], None), (4, ["2"], None), (6, ["3"], None)]
    assert [(c["nombre"], c["num_examenes"]) for c in datos["paginas_enunciado"]] == [("Enunciado, página 1", 4)]
    # Exam 2's last sheet, nothing read: the guess, always a look
    assert _hojas(datos, 16)[2]["problemas"] == ["3"] and _hojas(datos, 16)[2]["duda"] == "sin leer"
    assert datos["cuentas"] == {"1": 4, "2": 4, "3": 4}


def test_choosing_confirming_and_undoing(state):
    datos = problemas.elegir(state, 22, ["2"])
    assert _hojas(datos, 16)[2] | {"sugeridos": None} == {
        "pagina": 22, "problemas": ["2"], "elegido": True, "duda": None, "sugeridos": None, "con_reverso": True}
    assert next(e for e in datos["examenes"] if e["inicio"] == 16)["faltan"] == ["3"]
    numero = datos["deshacer"]
    deshacer.deshacer(state, numero)
    assert _hojas(problemas.vista(state), 16)[2]["duda"] == "sin leer"
    assert _hojas(problemas.confirmar(state, 22), 16)[2]["duda"] is None


def test_two_problems_on_one_sheet(state):
    datos = problemas.elegir(state, 4, ["3", "2"])
    assert _hojas(datos, 0)[1]["problemas"] == ["3", "2"]
    with pytest.raises(Rechazo, match="uno o dos"):
        problemas.elegir(state, 4, ["1", "2", "3"])
    with pytest.raises(Rechazo, match="uno o dos"):
        problemas.elegir(state, 4, ["9"])
    with pytest.raises(Rechazo, match="uno o dos"):
        problemas.elegir(state, 4, ["Enunciado", "1"])
    # a statement page not recognised as one: sent to the statement
    assert _hojas(problemas.elegir(state, 6, ["Enunciado"]), 0)[2]["problemas"] == ["Enunciado"]
    assert problemas.decidir(state)["paginas"][6] == ["Enunciado"]


def test_only_answer_sheets_take_a_problem(state):
    for pagina in (0, 3, 99, "2", None):
        with pytest.raises(Rechazo):
            problemas.elegir(state, pagina, ["1"])


def test_a_statement_page_sent_to_a_problem(state):
    datos = problemas.destino_enunciado(state, "posicion:0", "1")
    assert datos["paginas_enunciado"][0]["destino"] == "1"
    assert next(e for e in datos["examenes"] if e["inicio"] == 0)["enunciado"][0]["destino"] == "1"
    with pytest.raises(Rechazo, match="no está en la lista"):
        problemas.destino_enunciado(state, "posicion:0", "bonus")
    with pytest.raises(Rechazo, match="no existe"):
        problemas.destino_enunciado(state, "posicion:7", "1")


def test_changing_the_list_proposes_again_from_the_same_readings(state):
    problemas.elegir(state, 22, ["2"])
    datos = problemas.cambiar_lista(state, "1-2, bonus")
    assert datos["lista"] == ["1", "2", "bonus"]
    assert _hojas(datos, 0)[2]["problemas"] != ["3"]  # 3 isn't listed any more
    assert _hojas(datos, 16)[2]["problemas"] == ["2"]  # a choice still listed: kept
    with pytest.raises(Rechazo) as e:
        problemas.cambiar_lista(state, "1-3, 2")
    assert e.value.campo == "problemas"


def test_without_a_list_the_numbers_read(state):
    state.problemas = []
    datos = problemas.vista(state)
    assert datos["lista"] == ["1", "2", "3"] and datos["lista_dada"] is False


def test_not_asked_for(state):
    state.problemas = None
    with pytest.raises(Rechazo) as e:
        problemas.vista(state)
    assert e.value.status == 404
