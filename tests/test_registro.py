"""The record of the review's decisions (web/registro.py): what each screen
writes in it, what an earlier step's change overrides, undo, and what the
export's report says of it -- tested without Flask or OCR."""

import copy

import pytest

from aurora_exam_splitter.core.blank_pages import BlankPages
from aurora_exam_splitter.core.roster import Student
from aurora_exam_splitter.core.split_plan import NoReading, Proposal, SplitPlan
from aurora_exam_splitter.web.aplicacion import asignacion, comun, cortes, deshacer, limpieza
from aurora_exam_splitter.web.aplicacion.comun import CAMBIO_DE_CORTES
from aurora_exam_splitter.web.informe import cambios
from aurora_exam_splitter.web.registro import Registro, Tipo
from aurora_exam_splitter.web.state import AppState

ALUMNOS = [Student("1", "Marie Curie"), Student("2", "Niels Bohr"), Student("3", "Enrico Fermi")]
TOTAL = 12


class _EnOrden(NoReading):
    """Stand-in proposer: the students in order."""

    def propose(self, boundaries, total_pages):
        ids = [s.id_alumno for s in ALUMNOS]
        return Proposal(assignments={p: ids[i] if i < len(ids) else None for i, p in enumerate(boundaries)})


@pytest.fixture
def state():
    s = AppState()
    s.plan = SplitPlan(total_pages=TOTAL, boundaries=[0, 4, 8], roster=ALUMNOS, proposer=_EnOrden())
    yield s
    s.cleanup()


def _cambios(state, inicio, fin):
    return cambios(inicio, fin, state.plan, state.decisiones, [("a.pdf", 0)])


def test_copiar_no_comparte_nada():
    r = Registro()
    r.decidir(Tipo.MODELO, 0, "B", "A")
    copia = copy.copy(r)
    r.anular(Tipo.MODELO, "motivo")
    assert copia.valores(Tipo.MODELO) == {0: "B"} and copia.anuladas == []
    assert r.valores(Tipo.MODELO) == {} and r.anuladas[0].motivo == "motivo"


def test_un_estudiante_elegido_se_apunta_con_la_propuesta(state):
    asignacion.reasignar(state, 0, "2")
    d = state.decisiones.ver(Tipo.ESTUDIANTE, 0)
    assert (d.valor, d.propuesto, d.cambia) == ("2", "1", True)
    assert _cambios(state, 0, 4) == "Estudiante: Aurora propuso Marie Curie, cambiado a Niels Bohr"
    asignacion.reasignar(state, 8, "3")  # confirming isn't a change
    assert not state.decisiones.ver(Tipo.ESTUDIANTE, 8).cambia and _cambios(state, 8, 12) == ""


def test_quitar_un_estudiante_anula_lo_elegido_en_el_otro_examen(state):
    asignacion.reasignar(state, 0, "2")
    asignacion.reasignar(state, 8, "2")
    assert state.decisiones.ver(Tipo.ESTUDIANTE, 0) is None
    assert "anulada al darle ese estudiante a otro examen: Niels Bohr" in _cambios(state, 0, 4)


def test_un_corte_anula_solo_los_estudiantes_de_los_examenes_que_cambian(state):
    asignacion.reasignar(state, 0, "3")
    asignacion.reasignar(state, 4, "1")
    numero = cortes.anadir_corte(state, 6)["deshacer"]  # inside the exam at 4
    assert state.decisiones.valores(Tipo.ESTUDIANTE) == {0: "3"}
    assert [(d.clave, d.motivo) for d in state.decisiones.anuladas] == [(4, CAMBIO_DE_CORTES)]
    assert _cambios(state, 6, 8) == "Corte añadido a mano"
    assert _cambios(state, 4, 6) == "Elección anulada al cambiar los cortes: Marie Curie"
    deshacer.deshacer(state, numero)
    assert state.decisiones.valores(Tipo.ESTUDIANTE) == {0: "3", 4: "1"} and state.decisiones.anuladas == []
    assert state.decisiones.ver(Tipo.CORTE, 6) is None


def test_un_corte_puesto_y_quitado_no_es_un_cambio(state):
    cortes.anadir_corte(state, 6)
    cortes.quitar_corte(state, 6)
    assert not state.decisiones.ver(Tipo.CORTE, 6).cambia and _cambios(state, 4, 8) == ""
    cortes.quitar_corte(state, 4)
    assert _cambios(state, 0, 8) == "Corte quitado a mano: página 5"


def test_la_limpieza_se_apunta_y_volver_a_la_propuesta_la_borra(state, monkeypatch):
    revision = BlankPages([0, 4, 8], TOTAL, {2: 0.0, 3: 0.0, 6: 0.0}, statement=False, sheets=True)
    monkeypatch.setattr(limpieza, "con_revision", lambda s: revision)
    monkeypatch.setattr(limpieza, "respuesta_paginas_blanco", lambda s, n=None: {"deshacer": n})
    state.paginas_blanco = revision
    assert {2, 3, 6} <= revision.removed_pages()  # blank: proposed for removal
    limpieza.marcar_paginas(state, [2, 3], False)
    limpieza.marcar_pagina(state, 6, True)  # as proposed
    assert state.decisiones.valores(Tipo.PAGINA) == {2: False, 3: False, 6: True}
    assert _cambios(state, 0, 4) == "Páginas mantenidas a mano: 3–4" and _cambios(state, 4, 8) == ""
    limpieza.propuesta(state)
    assert state.decisiones.valores(Tipo.PAGINA) == {}


def test_un_corte_conserva_la_limpieza_de_los_examenes_que_no_cambian(state, monkeypatch):
    puntos = {2: 0.0, 3: 0.0, 6: 0.0, 7: 0.0}

    def nueva(s, boundaries, **_):
        return BlankPages(boundaries, TOTAL, puntos, statement=False, sheets=True)

    monkeypatch.setattr(comun, "paginas_en_blanco", nueva)
    monkeypatch.setattr(comun, "orientar", lambda s: None)
    state.quitar_hojas, state.oscuridades = True, {0: b""}
    state.paginas_blanco = nueva(state, [0, 4, 8])
    for p in (2, 6):
        state.paginas_blanco.set_page(p, False)
        state.decisiones.decidir(Tipo.PAGINA, p, False, True)
    cortes.anadir_corte(state, 10)  # another exam: both stay
    assert comun.revision_paginas_blanco(state).choices()[0] == {2: False, 6: False}
    cortes.quitar_corte(state, 4)  # 0-4 and 4-8 become one: both exams changed
    assert comun.revision_paginas_blanco(state).choices()[0] == {}
    assert state.decisiones.valores(Tipo.PAGINA) == {}
    assert _cambios(state, 0, 8) == ("Corte quitado a mano: página 5; "
                                     "Limpieza elegida a mano, anulada al cambiar los cortes: 3, 7")
