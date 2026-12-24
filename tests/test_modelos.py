"""Which model each exam gets (web/modelos.py): the words printed on the
covers, and the models screen's choices -- tested without Flask."""

import pytest

from aurora_exam_splitter.core.boundary_detector import OcrLine
from aurora_exam_splitter.web.modelos import lecturas_de_modelo, modelos_por_examen
from aurora_exam_splitter.web.registro import Tipo
from aurora_exam_splitter.web.state import AppState

CORTES = [0, 4, 8, 12]


@pytest.fixture
def estado():
    """Four covers: "Modelo A" twice, then "Modelo B" twice."""
    e = AppState()
    e.lineas_paginas = {p: [OcrLine(f"EXAMEN FINAL Modelo {letra}", (0.2, 0.1, 0.8, 0.14))]
                        for p, letra in zip(CORTES, "AABB", strict=True)}
    yield e
    e.cleanup()


def test_los_modelos_por_las_palabras_de_la_portada(estado):
    nombres, examenes = lecturas_de_modelo(estado, CORTES)
    assert nombres == ["Modelo A", "Modelo B"]
    assert [examenes[p].modelo for p in CORTES] == ["Modelo A", "Modelo A", "Modelo B", "Modelo B"]
    assert not any(e.dudoso for e in examenes.values())


def test_elegir_otro_que_el_leido_queda_en_ambar_hasta_confirmarlo(estado):
    estado.decisiones.decidir(Tipo.MODELO, 0, "Modelo B")  # read A: a misclick, maybe
    examen = lecturas_de_modelo(estado, CORTES)[1][0]
    assert examen.modelo == "Modelo B" and examen.leido == "Modelo A"
    assert examen.distinto and examen.dudoso
    estado.decisiones.decidir(Tipo.MODELO, 0, "Modelo B", confirmada=True)  # pressed again
    examen = lecturas_de_modelo(estado, CORTES)[1][0]
    assert examen.modelo == "Modelo B" and not examen.dudoso and not examen.distinto


def test_elegir_el_leido_no_avisa_y_sin_modelo_cuenta_como_otro(estado):
    estado.decisiones.decidir(Tipo.MODELO, 0, "Modelo A")
    estado.decisiones.decidir(Tipo.MODELO, 4, None)
    _, examenes = lecturas_de_modelo(estado, CORTES)
    assert not examenes[0].dudoso  # the one read: confirmed
    assert examenes[4].modelo is None and examenes[4].distinto  # «Sin modelo» isn't the one read
    assert modelos_por_examen(estado, CORTES)[4] is None


def test_con_un_solo_modelo_no_hay_nada_que_separar(estado):
    estado.lineas_paginas = {p: [OcrLine("EXAMEN FINAL Modelo A", (0.2, 0.1, 0.8, 0.14))] for p in CORTES}
    assert lecturas_de_modelo(estado, CORTES) == ([], {})
